// USB commands only access fixed programs and the two candidate scan buffers.
#include <inttypes.h>
#include <stdatomic.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/usb_serial_jtag.h"
#include "esp_rom_sys.h"
#include "esp_sleep.h"
#include "esp_timer.h"
#include "hal/usb_serial_jtag_ll.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "images.h"

static i2c_master_bus_handle_t bus;
static i2c_master_dev_handle_t touch;
static const int timeout = 50;

static void wait_ms(unsigned ms) { vTaskDelay(pdMS_TO_TICKS(ms) + 1); }

static void send_line(const char* s) {
  usb_serial_jtag_write_bytes(s, strlen(s), pdMS_TO_TICKS(200));
  usb_serial_jtag_write_bytes("\n", 1, pdMS_TO_TICKS(200));
}

static bool add(uint8_t addr, i2c_master_dev_handle_t* dev) {
  i2c_device_config_t cfg = {.device_address = addr, .scl_speed_hz = 100000};
  return i2c_master_bus_add_device(bus, &cfg, dev) == ESP_OK;
}

static bool board(void) {
  i2c_master_bus_config_t cfg = {.i2c_port = I2C_NUM_0,
                                 .sda_io_num = 2,
                                 .scl_io_num = 1,
                                 .clk_source = I2C_CLK_SRC_DEFAULT,
                                 .glitch_ignore_cnt = 7,
                                 .flags.enable_internal_pullup = true};
  i2c_master_dev_handle_t rtc;
  if (i2c_new_master_bus(&cfg, &bus) != ESP_OK || !add(0x51, &rtc)) return false;
  for (int i = 0; i < 2; ++i) {
    uint8_t reg = 2, seconds;
    if (i2c_master_transmit_receive(rtc, &reg, 1, &seconds, 1, timeout) != ESP_OK || (seconds & 15) > 9 ||
        (seconds & 0x70) > 0x50 ||
        (i2c_master_probe(bus, 0x62, timeout) != ESP_OK && i2c_master_probe(bus, 0x40, timeout) != ESP_OK))
      return false;
    wait_ms(2);
  }
  return add(0x40, &touch) && gpio_set_level(4, 1) == ESP_OK && gpio_set_direction(4, GPIO_MODE_OUTPUT) == ESP_OK &&
         gpio_hold_dis(4) == ESP_OK && gpio_set_level(3, 0) == ESP_OK &&
         gpio_set_direction(3, GPIO_MODE_OUTPUT) == ESP_OK && gpio_hold_dis(3) == ESP_OK &&
         gpio_set_direction(9, GPIO_MODE_INPUT) == ESP_OK;
}

static char error[100] = "ERROR";

static bool result(char op, uint8_t reg, size_t n, esp_err_t rc) {
  if (rc == ESP_OK) return true;
  snprintf(error, sizeof error, "ERROR %c %02x %u %x", op, reg, (unsigned)n, rc);
  return false;
}

static bool read_reg(uint8_t reg, void* out, size_t n) {
  return result('R', reg, n, i2c_master_transmit_receive(touch, &reg, 1, out, n, timeout));
}

static bool write_reg(uint8_t reg, const uint8_t* data, size_t n) {
  uint8_t tx[65] = {reg};
  if (n > 64) return false;
  memcpy(tx + 1, data, n);
  return result('W', reg, n, i2c_master_transmit(touch, tx, n + 1, timeout));
}

static bool set(uint8_t reg, uint8_t value, unsigned ms) {
  if (!write_reg(reg, &value, 1)) return false;
  if (ms) wait_ms(ms);
  return true;
}

static bool halt(void) {
  const uint8_t zero[4] = {0};
  if (!set(0xe0, 0x88, 20) || !set(0xe4, 4, 10) || !write_reg(0xbc, zero, 4)) return false;
  wait_ms(10);
  return true;
}

static bool upload(const uint8_t* image, size_t n) {
  for (size_t i = 0; i < n; i += 129) {
    if (!set(0xf0, image[i], 0) || !write_reg(0, image + i + 1, 64) || !write_reg(0x40, image + i + 65, 64))
      return false;
  }
  return true;
}

static bool read_pages(unsigned addr, uint8_t* data, size_t left, unsigned chunk);

// Index each 64-byte write separately to share payloads in bridge RAM.
// Snapshot and retry replays place the table at page 108, beyond the code.
static bool indexed_table(const uint8_t* index, unsigned first, unsigned count, bool verify) {
  for (unsigned page = first; page < first + count; ++page) {
    if (!verify && !set(0xf0, page, 0)) return false;
    for (unsigned reg = 0; reg < 128; reg += 64) {
      unsigned block = index[0] | (index[1] << 8);
      if (block >= sizeof fixed_pieces / 8) return false;
      const uint8_t* pieces = fixed_pieces + 8 * block;
      uint8_t data[64];
      for (unsigned i = 0; i < 4; ++i) {
        unsigned chunk = pieces[2 * i] | (pieces[2 * i + 1] << 8);
        if (chunk >= sizeof fixed_data / 16) return false;
        memcpy(data + 16 * i, fixed_data + 16 * chunk, 16);
      }
      if (verify) {
        uint8_t actual[64];
        if (!read_pages(page * 128 + reg, actual, sizeof actual, 64)) return false;
        if (memcmp(actual, data, sizeof actual)) {
          snprintf(error, sizeof error, "ERROR fixed table page %u offset %u", page, reg);
          return false;
        }
      } else if (!write_reg(reg, data, 64)) return false;
      index += 2;
    }
  }
  return true;
}

static bool fixed_table(unsigned bank, unsigned first, bool verify) {
  enum { BANKS = 48, STRIDE = 32 * 2 * 2 };
  _Static_assert(sizeof fixed_index == BANKS * STRIDE, "unexpected fixed bank count");
  return bank < BANKS && indexed_table(fixed_index + bank * STRIDE, first, 32, verify);
}

static bool upload_fixed(unsigned bank) { return fixed_table(bank, 32, false); }

static bool upload_and_restart(const uint8_t* image, size_t n) {
  return upload(image, n) && set(0xe0, 0, 10) && halt() && set(0xe0, 0, 50);
}

static bool prepare_timed(int64_t* reset) {
  if (gpio_set_level(3, 0) != ESP_OK) return false;
  wait_ms(20);
  if (gpio_set_level(3, 1) != ESP_OK) return false;
  wait_ms(50);
  if (reset) *reset = esp_timer_get_time();
  uint8_t probe;
  read_reg(0xf0, &probe, 1);
  wait_ms(2);
  if (!set(0xf0, 0x12, 2) || !read_reg(0xf0, &probe, 1)) return false;
  for (int i = 0; i < 2; ++i) {
    if (!set(0xe0, 0x88, 20) || !set(0x80, 3, 5) || !set(0xe4, 4, 5) || !set(0xe0, 0, 20) || !halt() ||
        (i == 0 && !halt()))
      return false;
  }
  return true;
}

static bool prepare(void) { return prepare_timed(NULL); }

// One GPIO3 reset per request. Time all phases on the ESP32 before sending USB data.
static bool boot_trial(unsigned trial) {
  static const uint8_t* const images[] = {boot32, boot16, boot8, boot4};
  _Static_assert(sizeof boot32 == sizeof boot16 && sizeof boot32 == sizeof boot8 &&
                 sizeof boot32 == sizeof boot4, "boot images must have the same page count");
  unsigned index = trial % 4, samples = 32 >> index;
  int64_t start = esp_timer_get_time(), reset;
  if (!prepare_timed(&reset)) return false;
  int64_t prepared = esp_timer_get_time();
  if (!upload(images[index], sizeof boot32)) return false;
  int64_t uploaded = esp_timer_get_time();
  if (!set(0xe0, 0, 0)) return false;

  int64_t deadline = uploaded + 2000000;
  uint32_t state[2], live[2], confirm[2], reports[2][2];
  int64_t observed[4];
  for (unsigned phase = 0; phase < 4; ++phase) {
    for (;;) {
      if (esp_timer_get_time() >= deadline) {
        snprintf(error, sizeof error, "ERROR boot timeout in phase %u", phase);
        return false;
      }
      if (phase < 2) {
        uint32_t marker = phase ? 0x47534c39 : 0x47534c35;
        if (!read_reg(0xb0, state, 4)) return false;
        if (state[0] == marker) break;
      } else {
        if (!read_reg(0x80, live, sizeof live)) return false;
        if (!live[0] || (phase == 3 && live[0] == reports[0][0])) continue;
        if (!read_reg(0x80, confirm, sizeof confirm)) return false;
        if (!memcmp(live, confirm, sizeof live)) break;
      }
    }
    observed[phase] = esp_timer_get_time();
    if (phase >= 2) {
      memcpy(reports[phase - 2], live, sizeof live);
      if (!read_reg(0xb0, state, sizeof state)) return false;
      if (state[0] != 0x47534c37 || state[1] != live[0]) {
        strcpy(error, "ERROR boot signature or heartbeat mismatch");
        return false;
      }
    }
  }
  char line[144];
  snprintf(line, sizeof line, "* %u %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64 " %" PRId64
           " %" PRId64 " %" PRId64 " %lu %08lx %lu %08lx", samples, reset - start, prepared - start,
           uploaded - start, observed[0] - start, observed[1] - start, observed[2] - start, observed[3] - start,
           reports[0][0], reports[0][1], reports[1][0], reports[1][1]);
  send_line(line);
  return true;
}

// Prime the page window before the actual read. Never read across a page boundary.
static bool read_window(uint8_t reg, void* data, unsigned n) {
  if (!result('P', reg, n, i2c_master_transmit(touch, &reg, 1, timeout))) return false;
  esp_rom_delay_us(100);
  return result('M', reg, n, i2c_master_receive(touch, data, n, timeout));
}

static bool read_pages(unsigned addr, uint8_t* data, size_t left, unsigned chunk) {
  while (left) {
    unsigned off = addr % 128;
    unsigned n = left < 128 - off ? left : 128 - off;
    if (n > chunk) n = chunk;
    uint32_t discard;
    uint32_t page = addr / 128;
    if (!write_reg(0xf0, (uint8_t*)&page, 4)) return false;
    read_window(off, &discard, 4);
    if (!read_window(off, data, n) && !read_window(off, data, n) && !read_window(off, data, n)) return false;
    left -= n;
    addr += n;
    data += n;
  }
  return true;
}

static bool memory(unsigned addr, uint8_t* data, size_t left) {
  return read_pages(addr, data, left, 32);
}

#define SHORT_SIGNATURE 0x47534c4a
#define CANDIDATE_SIGNATURE 0x47534c60
#define SECOND_SIGNATURE 0x47534c50
#define BOUNDARY_SIGNATURE 0x47534c4c
#define BOUNDARY_SHORT_SIGNATURE 0x47534c4d
#define BOUNDARY_PAIRED_SIGNATURE 0x47534c4e
#define BOUNDARY_SECOND_SIGNATURE 0x47534c4f
#define HELD_DISTANT 0x0a
// Keep the internal tag outside the printable sweep commands, including 't'.
#define HELD_INJECTED ((char)0x80)
#define HELD_SINGLE ((char)0x81)
#define HELD_RISE ((char)0x82)
#define HELD_SECONDARY ((char)0x83)
#define HELD_LIVE_PAIRS ((char)0x84)
#define HELD_MARGIN ((char)0x85)
#define HELD_MARGIN_LIVE ((char)0x86)
#define HELD_QUIET ((char)0x87)
#define HELD_RETRY ((char)0x88)
#define HELD_RETRY_LIVE ((char)0x89)
#define HELD_GRID 0x0d
#define HELD_REFERENCE 0x0b
#define HELD_FOLLOW 0x0c
#define HELD_NEIGHBORHOOD 0x04
#define HELD_EIGHT 0x06
#define HELD_SECOND 0x08

// HELD_NEIGHBORHOOD uses the second-lowest image with two more rows from the same scan slot.
static bool held_snapshot(char tag) {
  return tag == HELD_SECONDARY || tag == HELD_LIVE_PAIRS || tag == HELD_MARGIN ||
         tag == HELD_MARGIN_LIVE || tag == HELD_QUIET || tag == HELD_RETRY || tag == HELD_RETRY_LIVE;
}
static bool held_timed(char tag) {
  return tag == HELD_DISTANT || tag == HELD_INJECTED || tag == HELD_SINGLE || tag == HELD_RISE ||
         held_snapshot(tag);
}
static bool held_grid(char tag) { return tag == HELD_GRID || held_timed(tag); }
static bool held_second(char tag) { return tag == HELD_SECOND || tag == HELD_NEIGHBORHOOD || held_grid(tag); }
static bool held_short(char tag) { return tag == HELD_EIGHT || held_second(tag); }
static unsigned held_width(char tag) { return held_grid(tag) ? 140 : tag == HELD_NEIGHBORHOOD ? 40 : 20; }
static bool held_bezel(char tag) { return tag == 'P' || held_short(tag); }
static unsigned held_first(char tag) { return held_short(tag) ? 17 : 65; }

// The verification slots retain original differences across the screen.
static uint32_t held_signature(char tag) {
  if (tag == HELD_DISTANT) return 0x47534c51;
  if (tag == HELD_INJECTED) return 0x47534c52;
  if (tag == HELD_SINGLE) return 0x47534c53;
  if (tag == HELD_RISE) return 0x47534c54;
  if (tag == HELD_SECONDARY) return 0x47534c57;
  if (tag == HELD_LIVE_PAIRS) return 0x47534c58;
  if (tag == HELD_MARGIN) return 0x47534c5a;
  if (tag == HELD_MARGIN_LIVE) return 0x47534c5b;
  if (tag == HELD_QUIET) return 0x47534c5d;
  if (tag == HELD_RETRY) return 0x47534c61;
  if (tag == HELD_RETRY_LIVE) return 0x47534c62;
  if (tag == HELD_EIGHT) return SHORT_SIGNATURE;
  if (held_second(tag)) return SECOND_SIGNATURE;
  if (tag == 'P') return 0x47534c3f;
  if (tag == '.') return 0x47534c3d;
  if (tag == '#') return 0x47534c3c;
  if (tag == '|') return 0x47534c3b;
  if (tag == '{') return 0x47534c3a;
  return tag == '(' ? 0x47534c37 : 0;
}

// Larger snapshots need faster page reads. Keep reset, upload and other probes at 100 kHz.
static i2c_master_dev_handle_t neighborhood_reader, grid_reader;

static bool held_sums(char tag, unsigned first, uint32_t index, char phase) {
  unsigned width = held_width(tag);
  static uint32_t sums[2][141];
  for (unsigned bank = 0; bank < 2; ++bank) {
    unsigned base = 0x4e80 + 640 * bank;
    if (held_grid(tag)) {
      if (!read_pages(base, (uint8_t*)sums[bank], sizeof sums[bank], 64)) return false;
      continue;
    }
    if (!memory(base + 4 * first, (uint8_t*)sums[bank], 4 * width)) return false;
    if (held_bezel(tag) && !memory(base + 4 * 140, (uint8_t*)&sums[bank][width], 4)) return false;
  }
  // The longest grid header is 2,541 bytes. Keep it off the main task stack.
  static char line[2560];
  char label = tag;
  if (tag == HELD_GRID) label = 'g';
  if (tag == HELD_DISTANT) label = 'd';
  if (tag == HELD_INJECTED) label = 't';
  if (tag == HELD_SINGLE) label = 'u';
  if (tag == HELD_RISE) label = 'v';
  if (tag == HELD_SECONDARY) label = 'w';
  if (tag == HELD_LIVE_PAIRS) label = 'x';
  if (tag == HELD_MARGIN) label = 'y';
  if (tag == HELD_MARGIN_LIVE) label = 'z';
  if (tag == HELD_QUIET) label = 'q';
  if (tag == HELD_RETRY) label = 'k';
  if (tag == HELD_RETRY_LIVE) label = 'j';
  if (tag == HELD_NEIGHBORHOOD) label = 'n';
  if (tag == HELD_SECOND) label = 'S';
  if (tag == HELD_EIGHT) label = '8';
  int pos = phase ? snprintf(line, sizeof line, "%c %u ", phase, first) : 0;
  pos += snprintf(line + pos, sizeof line - pos, "%c %lu", label, index);
  for (unsigned bank = 0; bank < 2; ++bank)
    for (unsigned i = 0; i < width + held_bezel(tag); ++i)
      pos += snprintf(line + pos, sizeof line - pos, " %08lx", sums[bank][i]);
  send_line(line);
  return true;
}

// Eight extended margin banks and a shorter pair of distinct quiet grids.
static unsigned quiet_stop(unsigned fixture) { return fixture == 8 ? 32 : 54; }

static bool quiet_start(unsigned fixture) {
  if (fixture > 8 || !upload(snapshot_replay, sizeof snapshot_replay) ||
      !fixed_table(32 + fixture, 108, false)) return false;
  // Dirty both slots and the phase trace on every reset. The reserved
  // fourth word tells only this fixed observer when to stop writing.
  uint32_t block[16];
  for (unsigned off = 0; off < 576 + 38 * 4; off += sizeof block) {
    memset(block, 0xa5, sizeof block);
    if (!off) block[3] = quiet_stop(fixture);
    if (!set(0xf0, (0x2800 + off) / 128, 0) ||
        !write_reg(off % 128, (uint8_t*)block, sizeof block)) return false;
  }
  return true;
}

static bool quiet_readback(unsigned fixture) {
  static uint32_t words[144 + 38];
  static char line[2 + 9 * (144 + 38)];
  unsigned count = 144 + quiet_stop(fixture) - 16;
  if (!fixed_table(32 + fixture, 108, true) ||
      !read_pages(0x2800, (uint8_t*)words, count * 4, 64)) return false;
  int pos = snprintf(line, sizeof line, "R");
  for (unsigned i = 0; i < count; ++i)
    pos += snprintf(line + pos, sizeof line - pos, " %08lx", words[i]);
  send_line(line);
  return true;
}

static bool held_start(char tag, unsigned first, char phase, unsigned fixture) {
  if (!prepare()) return false;
  switch (tag) {
    case '(': if (!upload(irq_touch, sizeof irq_touch)) return false; break;
    case '{': if (!upload(recovery, sizeof recovery)) return false; break;
    case HELD_EIGHT: if (!upload(combined8, sizeof combined8)) return false; break;
    case HELD_DISTANT:
      if (!upload(distant, sizeof distant)) return false;
      break;
    case HELD_LIVE_PAIRS:
      if (!upload(secondary_live, sizeof secondary_live)) return false;
      break;
    case HELD_MARGIN_LIVE:
      if (!upload(margin_live, sizeof margin_live)) return false;
      break;
    case HELD_RETRY_LIVE:
      if (!upload(retry_live, sizeof retry_live)) return false;
      break;
    case HELD_RETRY:
      if (fixture >= 7 || !upload(retry_replay, sizeof retry_replay) ||
          !fixed_table(41 + fixture, 108, false)) return false;
      break;
    case HELD_QUIET:
      if (!quiet_start(fixture)) return false;
      break;
    case HELD_MARGIN:
      if (fixture >= 8 || !upload(margin_replay, sizeof margin_replay) || !upload_fixed(32 + fixture)) return false;
      break;
    case HELD_SECONDARY:
      if (fixture >= 8 || !upload(secondary_replay, sizeof secondary_replay) || !upload_fixed(24 + fixture)) return false;
      break;
    case HELD_SINGLE:
    case HELD_RISE:
      if (tag == HELD_RISE) {
        if (fixture >= 16 || !upload(rise_replay, sizeof rise_replay)) return false;
      } else if (fixture >= 10 || !upload(single_replay, sizeof single_replay)) return false;
      // The first eight banks belong to distant recovery. Single and
      // rise share the next ten, followed by six rise-only cases.
      if (!upload_fixed(8 + fixture)) return false;
      break;
    case HELD_INJECTED:
      if (fixture >= 8 || !upload(distant_replay, sizeof distant_replay) || !upload_fixed(fixture)) return false;
      break;
    case HELD_GRID:
    case HELD_NEIGHBORHOOD:
    case HELD_SECOND: if (!upload(combined_second, sizeof combined_second)) return false; break;
    case 'P': if (!upload(bezel5, sizeof bezel5)) return false; break;
    case '.': if (!upload(recovery5, sizeof recovery5)) return false; break;
    case '#': if (!upload(recovery_join, sizeof recovery_join)) return false; break;
    case '|': if (!upload(recovery6, sizeof recovery6)) return false; break;
    default: return false;
  }
  if (!set(0xe0, 0, held_short(tag) ? 200 : 1100)) return false;
  uint32_t state[3];
  int64_t deadline = esp_timer_get_time() + 500000;
  do {
    if (!read_reg(0xb0, state, sizeof state)) return false;
    if (esp_timer_get_time() >= deadline) {
      strcpy(error, "ERROR no first held report");
      return false;
    }
  } while (state[0] != held_signature(tag) || state[1] != held_first(tag));
  // Fetch both full banks before scan 17 leaves the eight-slot ring.
  i2c_master_dev_handle_t normal = touch;
  if (held_grid(tag)) touch = grid_reader;
  bool ok = held_sums(tag, first, state[2], phase);
  touch = normal;
  return ok;
}

static bool held_frame(unsigned scan, char tag, unsigned first) {
  unsigned width = held_width(tag);
  uint32_t state[2], header[3], values[70], bezel_delta;
  bool recover = tag != '(';
  uint32_t signature = held_signature(tag);
  int64_t deadline = esp_timer_get_time() + 100000;
  do {
    if (!read_reg(0xb0, state, sizeof state)) return false;
    if (state[0] != signature || esp_timer_get_time() >= deadline) {
      strcpy(error, "ERROR held scan stopped");
      return false;
    }
  } while (state[1] < scan + held_timed(tag));
  uint32_t left = 0, snapshot[4];
  unsigned addr = 0x5400 + 320 * (scan & 7);
  // At channel 40 the second read can start at page offset 0x7c.
  // Include the previous word so that the page ends with an 8-byte read.
  unsigned begin = addr + 12 + 2 * first;
  unsigned skip = begin % 128 == 0x5c ? 1 : 0;
  if (held_grid(tag)) {
    // Aligned reads include the slot header, all screen cells, Home and padding.
    // The next index change fills word 75 with the previous scan's poll budget.
    uint32_t slot[80];
    unsigned bytes = held_snapshot(tag) ? 320 : held_timed(tag) ? 304 : 296;
    if (!read_pages(addr, (uint8_t*)slot, bytes, 64)) return false;
    if (held_snapshot(tag)) memcpy(snapshot, slot + 76, sizeof snapshot);
    if (held_timed(tag)) left = slot[75];
    memcpy(header, slot, sizeof header);
    memcpy(values, slot + 3, 2 * width);
    bezel_delta = slot[73];
  } else if (!memory(addr, (uint8_t*)header, recover ? 12 : 8) ||
             !memory(begin - 4 * skip, (uint8_t*)values, 2 * width + 4 * skip) ||
             (held_bezel(tag) && !memory(addr + 12 + 2 * 140, (uint8_t*)&bezel_delta, 4))) return false;
  if (!read_reg(0xb0, state, sizeof state)) return false;
  // Leave one scan of margin for the controller invalidating the next slot.
  if (header[0] != scan || state[0] != signature || state[1] < scan || state[1] >= scan + 7) {
    snprintf(error, sizeof error, "ERROR expected held scan %u, got %lu at %lu", scan, header[0], state[1]);
    return false;
  }
  char line[832];
  int pos = snprintf(line, sizeof line, ") %u %lu %08lx", scan, state[1], header[1]);
  if (recover) pos += snprintf(line + pos, sizeof line - pos, " %08lx", header[2]);
  if (held_timed(tag)) pos += snprintf(line + pos, sizeof line - pos, " %08lx", left);
  for (unsigned i = 0; i < width / 2; ++i) pos += snprintf(line + pos, sizeof line - pos, " %08lx", values[i + skip]);
  if (held_bezel(tag)) pos += snprintf(line + pos, sizeof line - pos, " %08lx", bezel_delta);
  if (held_snapshot(tag))
    for (unsigned i = 0; i < 4; ++i)
      pos += snprintf(line + pos, sizeof line - pos, " %08lx", snapshot[i]);
  // After the follow-up scan the list is immutable until the next reset.
  if ((tag == '#' || tag == '.' || held_bezel(tag)) && (header[2] >> 16) + 1 == scan) {
    uint32_t changes[14];
    if (!memory(0x3400, (uint8_t*)changes, sizeof changes)) return false;
    if (changes[0] < (held_bezel(tag) ? 1 : 2) || changes[0] > 12 || changes[0] > changes[1] || changes[1] > 13) {
      strcpy(error, "ERROR invalid lift counts");
      return false;
    }
    pos += snprintf(line + pos, sizeof line - pos, " + %lu %lu", changes[0], changes[1]);
    // 13 signals overflow. Only the initial group took effect.
    unsigned count = changes[1] == 13 ? changes[0] : changes[1];
    for (unsigned i = 0; i < count; ++i)
      pos += snprintf(line + pos, sizeof line - pos, " %08lx", changes[2 + i]);
  }
  send_line(line);
  return true;
}

// B4 is sent low byte first. A read across 0xa3ff -> 0xa400 can return
// 0xa4ff. Require two consecutive matching reads within a scan interval.
// The caller has already read B0 and B4. Never retry a signature change.
static bool confirm_heartbeat(uint32_t state[2]) {
  for (unsigned i = 0; i < 3; ++i) {
    uint32_t next[2];
    if (!read_reg(0xb0, next, sizeof next)) return false;
    if (next[0] != state[0]) {
      strcpy(error, "ERROR signature changed during heartbeat read");
      return false;
    }
    if (next[1] == state[1]) return true;
    state[1] = next[1];
  }
  strcpy(error, "ERROR unstable heartbeat");
  return false;
}

static bool rollover_sample(void) {
  uint32_t state[2];
  if (!read_reg(0xb0, state, sizeof state) || state[0] != 0x47534c42) return false;
  uint32_t first = state[1];
  if (!confirm_heartbeat(state)) return false;
  char line[32];
  snprintf(line, sizeof line, "/ %08lx %08lx", first, state[1]);
  send_line(line);
  return true;
}

// Only the producer touches I2C and error while recording. Keep acquiring
// even when the host pauses between requests or mid-USB transfer.
#define DRIFT_DEPTH 16
#define SHORT_BEZEL 0x05
#define SHORT_BEZEL_SIGNATURE 0x47534c4b

static uint32_t drift_marker(char tag) {
  if (tag == '+') return 0x47534c38;
  if (tag == 'J') return 0x47534c3e;
  if (tag == SHORT_BEZEL) return SHORT_BEZEL_SIGNATURE;
  return 0;
}

typedef struct {
  int64_t observed;
  uint32_t heartbeat, copy_us;
  uint32_t words[2 + 2 * 141 + 64 * 8];
} drift_record_t;

static QueueHandle_t drift_queue;
static atomic_bool drift_cancel, drift_done;
static bool drift_ok;
static uint32_t drift_signature;

static bool drift_block(drift_record_t* record, uint32_t block, uint32_t expected) {
  unsigned address = 0x1000 + (block & 3) * 0x1000;
  uint32_t state[2], again;
  int64_t deadline = esp_timer_get_time() + 2500000;
  for (;;) {
    if (drift_cancel) return true;
    if (!read_reg(0xb0, state, sizeof state) || !confirm_heartbeat(state)) return false;
    if (state[0] != drift_signature || state[1] < expected - 64 || esp_timer_get_time() >= deadline) {
      snprintf(error, sizeof error, "ERROR drift stopped or restarted before %lu, B0 %08lx B4 %lu",
               expected, state[0], state[1]);
      return false;
    }
    if (state[1] >= expected) break;
    wait_ms(20);
  }
  record->observed = esp_timer_get_time();
  record->heartbeat = state[1];
  if (!memory(address, (uint8_t*)record->words, sizeof record->words) ||
      !memory(address, (uint8_t*)&again, sizeof again)) return false;
  record->copy_us = esp_timer_get_time() - record->observed;
  if (record->words[0] != expected || again != expected) {
    snprintf(error, sizeof error, "ERROR drift block %lu overwritten (%lu, %lu)", expected, record->words[0], again);
    return false;
  }
  uint32_t sum = expected;
  for (unsigned i = 2; i < sizeof record->words / sizeof record->words[0]; ++i) sum += record->words[i];
  if (sum != record->words[1]) {
    snprintf(error, sizeof error, "ERROR drift checksum at %lu", expected);
    return false;
  }
  return true;
}

static void drift_producer(void* unused) {
  static drift_record_t record;
  // Slot zero always holds the first 64 post-baseline scans.
  uint32_t baseline = drift_signature == SHORT_BEZEL_SIGNATURE ? 16 : 64;
  for (uint32_t block = 0; ; ++block) {
    uint32_t end = baseline + (block + 1) * 64;
    if (!drift_block(&record, block, end)) break;
    if (drift_cancel) {
      drift_ok = true;
      break;
    }
    if (!xQueueSend(drift_queue, &record, 0)) {
      snprintf(error, sizeof error, "ERROR drift queue full at %lu (%u blocks)", end, DRIFT_DEPTH);
      break;
    }
  }
  drift_done = true;
  vTaskDelete(NULL);
}

static bool drift_begin(uint32_t signature) {
  drift_cancel = false;
  drift_done = false;
  drift_ok = false;
  drift_signature = signature;
  drift_queue = xQueueCreate(DRIFT_DEPTH, sizeof(drift_record_t));
  if (drift_queue && xTaskCreate(drift_producer, "drift", 4096, NULL, 3, NULL) == pdPASS) return true;
  if (drift_queue) vQueueDelete(drift_queue);
  drift_queue = NULL;
  strcpy(error, "ERROR allocating drift queue or task");
  return false;
}

// Join before final status, reset or reporting errors. A failed producer
// invalidates the run even if the host never requested the failed block.
static bool drift_stop(void) {
  drift_cancel = true;
  while (!drift_done) wait_ms(1);
  vQueueDelete(drift_queue);
  drift_queue = NULL;
  return drift_ok;
}

static bool drift_send(void) {
  static drift_record_t record;
  while (!xQueueReceive(drift_queue, &record, pdMS_TO_TICKS(50))) {
    if (drift_done) return false;
  }
  if (drift_done) return false;
  unsigned pending = uxQueueMessagesWaiting(drift_queue);

  // One logical line, in pieces smaller than the USB transmit ring.
  char chunk[256];
  int n = snprintf(chunk, sizeof chunk, "/ %" PRId64 " %lu q%u t%lu ",
                   record.observed, record.heartbeat, pending, record.copy_us);
  const TickType_t wait = pdMS_TO_TICKS(20000);
  if (usb_serial_jtag_write_bytes(chunk, n, wait) != n) return false;
  const char hex[] = "0123456789abcdef";
  n = 0;
  for (unsigned i = 0; i < sizeof record.words; ++i) {
    uint8_t byte = ((uint8_t*)record.words)[i];
    chunk[n++] = hex[byte >> 4];
    chunk[n++] = hex[byte & 15];
    if (n == sizeof chunk || i + 1 == sizeof record.words) {
      if (usb_serial_jtag_write_bytes(chunk, n, wait) != n) return false;
      n = 0;
    }
  }
  return usb_serial_jtag_write_bytes("\n", 1, wait) == 1;
}

static bool status(void) {
  uint32_t id = 0, regs[4] = {0}, sample = 0;
  if (!read_reg(0xb0, regs, 16)) return false;
  // Include the initial and final drift checks, leaving the fast counter alone.
  if ((regs[0] == 0x47534c38 || regs[0] == 0x47534c3e || regs[0] == SHORT_BEZEL_SIGNATURE) &&
      !confirm_heartbeat(regs)) return false;
  if (!read_reg(0xfc, &id, 4) || !memory(0, (uint8_t*)&sample, 4)) return false;
  char line[120];
  snprintf(line, sizeof line, "S %08lx %08lx %08lx %08lx %08lx %08lx", id, regs[0], regs[1], regs[2], regs[3], sample);
  send_line(line);
  return true;
}

// Both reads must agree before logging an OEM report. Its timestamp precedes the slow matrix read.
static bool frame(unsigned address, bool independent) {
  uint8_t data[320], report[8], check[8];
  uint32_t before, after;
  int irq = gpio_get_level(9);
  bool stable = !independent && read_reg(0x80, report, sizeof report) &&
                read_reg(0x80, check, sizeof check) && !memcmp(report, check, sizeof report);
  if (!read_reg(0xb4, &before, 4) || !memory(address, data, sizeof data) || !read_reg(0xb4, &after, 4)) return false;
  if (independent) {
    uint32_t signature;
    if (!read_reg(0xb0, &signature, sizeof signature)) return false;
    if (signature != 0x47534c36 || before == after) {
      strcpy(error, "ERROR independent scan stopped");
      return false;
    }
  }
  char line[710];
  int pos = snprintf(line, sizeof line, "%c %04x %08lx %08lx %d ", independent ? 'I' : 'F',
                     address, before, after, irq);
  const char hex[] = "0123456789abcdef";
  for (unsigned i = 0; i < sizeof data; ++i) {
    line[pos++] = hex[data[i] >> 4];
    line[pos++] = hex[data[i] & 15];
  }
  if (stable) {
    line[pos++] = ' ';
    for (unsigned i = 0; i < sizeof report; i++) {
      line[pos++] = hex[report[i] >> 4];
      line[pos++] = hex[report[i] & 15];
    }
  }
  line[pos] = 0;
  send_line(line);
  return true;
}

// Never read a partial capture.
static bool complete(unsigned base, unsigned bytes) {
  uint32_t used = 0;
  for (int retry = 0; retry < 100; ++retry) {
    if (!memory(base - 4, (uint8_t*)&used, sizeof used)) return false;
    if (used == bytes) return true;
    if (used > bytes) break;
    wait_ms(10);
  }
  snprintf(error, sizeof error, "ERROR snapshot byte count %08lx", used);
  return false;
}

enum { MAP_ROWS = 5, DATA_WORDS = 75, MAP_WORDS = 4 + 2 * DATA_WORDS };

enum { SWEEP_FIRST = 'a', SWEEP_LAST = 'z' };

static bool is_word_map(char tag) {
  return tag == 'Y' || tag == 'Z' || tag == '-' || tag == 'K' ||
         tag == ':' || tag == '=' || tag == '_' || tag == '~' || tag == '@' || (tag >= '0' && tag <= '9') ||
         (tag >= SWEEP_FIRST && tag <= SWEEP_LAST);
}

// GPIO9 stays an input. Timestamp both edges even while the task is reading I2C.
typedef struct {
  int64_t time;
  int level;
} edge_t;

static QueueHandle_t edges;
static volatile bool overflow;

static void on_edge(void* arg) {
  edge_t edge = {esp_timer_get_time(), gpio_get_level(9)};
  BaseType_t wake = pdFALSE;
  if (xQueueSendFromISR(edges, &edge, &wake) != pdTRUE) overflow = true;
  if (wake) portYIELD_FROM_ISR();
}

static bool listen_gpio9(gpio_int_type_t trigger) {
  static gpio_int_type_t installed;
  if (edges) return installed == trigger;
  edges = xQueueCreate(64, sizeof(edge_t));
  if (!edges || gpio_install_isr_service(0) != ESP_OK ||
      gpio_set_intr_type(9, trigger) != ESP_OK ||
      gpio_isr_handler_add(9, on_edge, NULL) != ESP_OK) return false;
  installed = trigger;
  return true;
}

static bool irq_sample(void) {
  if (!listen_gpio9(GPIO_INTR_ANYEDGE)) return false;
  // The timeout also samples the silent control. Do no I2C work in the ISR.
  edge_t batch[32];
  unsigned n = xQueueReceive(edges, batch, pdMS_TO_TICKS(100)) == pdTRUE;
  int level = gpio_get_level(9);
  int64_t start = esp_timer_get_time();
  uint32_t live[2], check[2];
  unsigned attempts = 0;
  for (unsigned i = 1; i <= 4; ++i) {
    if (!read_reg(0x80, live, sizeof live) || !read_reg(0x80, check, sizeof check)) return false;
    if (!memcmp(live, check, sizeof live)) {
      attempts = i;
      break;
    }
  }
  int64_t end = esp_timer_get_time();
  while (n < 32 && xQueueReceive(edges, &batch[n], 0) == pdTRUE) ++n;
  if (overflow) {
    strcpy(error, "ERROR GPIO9 queue overflow");
    return false;
  }
  char line[100 + 32 * 24];
  int pos = snprintf(line, sizeof line, "^ %" PRId64 " %" PRId64 " %d %u %08lx %08lx",
                     start, end, level, attempts, live[0], live[1]);
  for (unsigned i = 0; i < n; ++i)
    pos += snprintf(line + pos, sizeof line - pos, " %" PRId64 ":%d", batch[i].time, batch[i].level);
  send_line(line);
  return true;
}

// Two fixed programs. The replay variant also loads read-only grids at 0x0c00.
enum { DUAL_LIVE = 0x60, DUAL_REPLAY = 0x5c };

// With '&', a nonzero deadline means the last report was a contact.
// Idle waits return to USB periodically without touching the I2C bus.
static bool coordinates(char cmd) {
  static int64_t deadline;
  const bool is_dual = cmd == DUAL_LIVE || cmd == DUAL_REPLAY;
  const bool peaks = cmd == '"' || is_dual;
  const bool snapshot = cmd == 'R' || peaks;
  uint32_t live[2], check[2], record[78], sequence, signature;
  char line[128];
  int pos = 0;
  if (cmd == '&') {
    if (!listen_gpio9(GPIO_INTR_POSEDGE)) return false;
    int64_t request = esp_timer_get_time();
    int64_t remaining = deadline ? deadline - request : 500000;
    TickType_t ticks = remaining > 0 ? pdMS_TO_TICKS((remaining + 999) / 1000) : 0;
    edge_t edge;
    bool fired = xQueueReceive(edges, &edge, ticks) == pdTRUE;
    if (overflow) {
      strcpy(error, "ERROR GPIO9 queue overflow");
      return false;
    }
    if (!fired && !deadline) {
      snprintf(line, sizeof line, "& %" PRId64 " %" PRId64, request, esp_timer_get_time());
      send_line(line);
      return true;
    }
    pos = snprintf(line, sizeof line, "& %" PRId64 " %" PRId64 " ", request, fired ? edge.time : 0);
  }
  int64_t start = !snapshot ? esp_timer_get_time() : 0;
  for (unsigned retry = 0; retry < 4; ++retry) {
    if (!read_reg(0x80, live, sizeof live) || !read_reg(0x80, check, sizeof check)) return false;
    if (!live[0] || memcmp(live, check, sizeof live)) continue;
    if (!snapshot) {
      // Recheck an active contact after 30 ms of silence, even if the release edge was lost.
      int64_t end = esp_timer_get_time();
      if (cmd == '&') deadline = live[1] ? end + 30000 : 0;
      snprintf(line + pos, sizeof line - pos, "< %08lx %08lx %" PRId64 " %" PRId64 " %u",
               live[0], live[1], end, end - start, retry + 1);
      send_line(line);
      return true;
    }
    // Peak timing becomes available one scan later. Read a completed slot.
    if (peaks && live[0] <= 65) continue;
    uint32_t wanted = live[0] - (peaks ? 1 : 0);
    unsigned base = 0x5400 + 320 * (wanted & 7);
    unsigned words = is_dual ? 78 : peaks ? 76 : 74;
    if (!memory(base, (uint8_t*)record, words * sizeof(uint32_t)) ||
        !memory(base, (uint8_t*)&sequence, sizeof sequence) ||
        !read_reg(0xb0, &signature, sizeof signature)) return false;
    uint32_t expected = peaks ? 0x47534c41 : 0x47534c37;
    if (is_dual) expected = cmd == DUAL_LIVE ? 0x47534c43 : 0x47534c44;
    if (signature != expected) break;
    if (sequence != wanted || record[0] != wanted || (!peaks && live[1] != record[1])) continue;
    char line[2 + 9 * 78];
    line[0] = peaks ? '"' : '>';
    if (is_dual) line[0] = cmd == DUAL_LIVE ? 'D' : 'T';
    for (unsigned i = 0; i < words; ++i) snprintf(line + 1 + i * 9, 10, " %08lx", record[i]);
    send_line(line);
    return true;
  }
  strcpy(error, "ERROR no stable coordinate report");
  return false;
}

// USB Serial/JTAG loses its clock during light sleep. Keep the batch in RAM
// and reconnect once, after the last read. No GPIO ISR runs in this mode.
enum { WAKE_TRIALS = 12 };
static char wake_rows[WAKE_TRIALS][112];
static unsigned wake_count, wake_index;

static bool wake_trial(char tag, char* line, size_t size) {
  // Enter during a known quiet part of each synthetic cycle.
  unsigned mask = tag == '[' ? 7 : tag == '}' ? 31 : 0;
  unsigned phase = tag == '[' ? 2 : tag == '}' ? 6 : 0;
  uint32_t before;
  int64_t limit = esp_timer_get_time() + 1000000;
  do {
    if (esp_timer_get_time() >= limit || !read_reg(0xb4, &before, sizeof before)) return false;
  } while ((before & mask) != phase);
  uint64_t timeout_us = tag == ']' ? 60000000 : tag == '}' ? 700000 : 200000;
  if (esp_sleep_enable_timer_wakeup(timeout_us) != ESP_OK) return false;

  int64_t start = esp_timer_get_time();
  esp_err_t rc = esp_light_sleep_start();
  int64_t end = esp_timer_get_time();
  int level = gpio_get_level(9);
  if (rc != ESP_OK && rc != ESP_ERR_SLEEP_REJECT) return false;
  uint32_t causes = rc == ESP_OK ? esp_sleep_get_wakeup_causes() : 0;
  char cause = rc == ESP_ERR_SLEEP_REJECT ? 'R' :
               causes == BIT(ESP_SLEEP_WAKEUP_GPIO) ? 'G' :
               causes == BIT(ESP_SLEEP_WAKEUP_TIMER) ? 'T' : '?';

  uint32_t live[2], check[2];
  for (unsigned i = 1; i <= 4; ++i) {
    if (!read_reg(0x80, live, sizeof live) || !read_reg(0x80, check, sizeof check)) return false;
    if (!live[0] || memcmp(live, check, sizeof live)) continue;
    int64_t done = esp_timer_get_time();
    snprintf(line, size, "$ %c %d %08lx %" PRId64 " < %08lx %08lx %" PRId64 " %" PRId64 " %u",
             cause, level, before, end - start, live[0], live[1], done, done - end, i);
    return true;
  }
  return false;
}

static bool wake_batch(char tag) {
  // Keep the board powered and the touch controller out of reset.
  if (edges || wake_count || gpio_sleep_sel_dis(4) != ESP_OK || gpio_sleep_sel_dis(3) != ESP_OK ||
      gpio_wakeup_enable(9, GPIO_INTR_HIGH_LEVEL) != ESP_OK ||
      esp_sleep_enable_gpio_wakeup() != ESP_OK) return false;
  send_line("ARMED");
  usb_serial_jtag_wait_tx_done(pdMS_TO_TICKS(200));
  wait_ms(250);
  usb_serial_jtag_ll_phy_enable_pad(false);
  unsigned count = tag == ']' ? 1 : WAKE_TRIALS;
  for (unsigned i = 0; i < count; ++i) {
    if (!wake_trial(tag, wake_rows[i], sizeof wake_rows[i])) {
      snprintf(wake_rows[i], sizeof wake_rows[i], "ERROR wake trial %u %.80s", i, error);
      wake_count = i + 1;
      break;
    }
    ++wake_count;
  }
  gpio_wakeup_disable(9);
  usb_serial_jtag_ll_phy_enable_pad(true);
  return true;
}

static bool snapshot(unsigned row, char tag) {
  uint32_t words[MAP_WORDS];
  bool map = is_word_map(tag);
  unsigned rows = map ? MAP_ROWS : 16;
  if (!tag || row >= rows) return false;
  bool startup = map || tag == 'J' || tag == 'N' || tag == 'V' || tag == 'W' || tag == 'X';
  unsigned base = startup ? 0x4e80 : 0x4e00;
  unsigned count = map ? MAP_WORDS : (startup ? 6 : 8);
  unsigned bytes = count * sizeof words[0];
  if (row == 0 && !complete(base, rows * bytes)) return false;
  if (!memory(base + row * bytes, (uint8_t*)words, bytes)) return false;
  if (map) {
    for (unsigned bank = 0; bank < 2; ++bank) {
      uint32_t sum = 0;
      for (unsigned i = 0; i < DATA_WORDS; ++i) sum += words[4 + bank * DATA_WORDS + i];
      if (sum != words[2 + bank]) {
        strcpy(error, "ERROR word map checksum");
        return false;
      }
    }
  }
  char line[2 + 9 * MAP_WORDS];
  line[0] = tag;
  for (unsigned i = 0; i < count; ++i) {
    snprintf(line + 1 + i * 9, 10, " %08lx", words[i]);
  }
  send_line(line);
  return true;
}

#if HAVE_SCAN
// Startup probes all replace the dispatch site and two pages in RAM.
static bool start_trace(char cmd) {
  const uint8_t* pages;
  switch (cmd) {
    case 'D': pages = mask_first; break;
    case 'E': pages = control_first; break;
    case 'N': pages = visibility_nop; break;
    case 'V': pages = visibility; break;
    case 'W': pages = freshness_once; break;
    case 'X': pages = freshness; break;
    case 'Y': pages = word_map_once; break;
    case 'Z': pages = word_map; break;
    case '1': pages = counter_read; break;
    case '2': pages = counter_skip; break;
    case '3': pages = counter_shift; break;
    case '4': pages = eviction_control; break;
    case '5': pages = eviction; break;
    case '6': pages = eviction_each; break;
    case '7': pages = eviction_fixed_only; break;
    case '8': pages = eviction_lines_only; break;
    case SWEEP_FIRST ... SWEEP_LAST:
      pages = sweep_reads + (cmd - SWEEP_FIRST) * sizeof mask_first;
      break;
    default: return false;
  }
  _Static_assert(sizeof mask_first == sizeof control_first && sizeof mask_first == sizeof visibility &&
                 sizeof mask_first == sizeof visibility_nop && sizeof mask_first == sizeof freshness_once &&
                 sizeof mask_first == sizeof freshness && sizeof mask_first == sizeof word_map &&
                 sizeof mask_first == sizeof word_map_once && sizeof mask_first == sizeof counter_read &&
                 sizeof mask_first == sizeof counter_skip && sizeof mask_first == sizeof counter_shift &&
                 sizeof mask_first == sizeof eviction_control && sizeof mask_first == sizeof eviction &&
                 sizeof mask_first == sizeof eviction_each && sizeof mask_first == sizeof eviction_fixed_only &&
                 sizeof mask_first == sizeof eviction_lines_only,
                 "different startup page counts");
  _Static_assert(sizeof sweep_reads == (SWEEP_LAST - SWEEP_FIRST + 1) * sizeof mask_first,
                 "unexpected address sweep size");
  unsigned bytes = is_word_map(cmd) ? MAP_ROWS * MAP_WORDS * sizeof(uint32_t) : 384;
  if (!prepare() || !upload(scan, sizeof scan) || !upload(pages, sizeof mask_first) ||
      !set(0xe0, 0, 50) || !complete(0x4e80, bytes)) return false;
  // The freshness probes publish their log just before enabling frame interrupts.
  if (cmd == 'W' || cmd == 'X' || is_word_map(cmd)) wait_ms(20);
  return status();
}

// Keep GPIO3 high. The register comparison keeps the live sampler at 0x4d80.
static bool handoff(const uint8_t* image, size_t n) {
  uint32_t state[2];
  if (!read_reg(0xb0, state, sizeof state)) return false;
  // The OEM frame loop takes its startup path for counts 0 through 40.
  if (state[0] != 0x5a5a5a5a || state[1] <= 40) {
    strcpy(error, "ERROR OEM startup incomplete");
    return false;
  }
  return halt() && upload_and_restart(image, n) && status();
}

static bool observe(void) {
  uint32_t state[7], counters[3];
  if (!read_reg(0x80, state, sizeof state) || !read_reg(0xb0, counters, sizeof counters)) return false;
  if (counters[0] != 0x47534c32) {
    strcpy(error, "ERROR monitor signature missing");
    return false;
  }
  char line[120];
  snprintf(line, sizeof line, "M %08lx %08lx %08lx %08lx %08lx %08lx %08lx %08lx %08lx %08lx",
           counters[0], counters[1], counters[2], state[0], state[1], state[2], state[3],
           state[4], state[5], state[6]);
  send_line(line);
  return true;
}
#endif

static bool upload_independent(char cmd) {
  switch (cmd) {
    case '0': return upload(independent_idle, sizeof independent_idle);
    case '-': return upload(independent_basic, sizeof independent_basic);
    case 'K': return upload(independent_mask, sizeof independent_mask);
    case '9': return upload(independent, sizeof independent);
    case ':': return upload(independent_seq0, sizeof independent_seq0);
    case '=': return upload(independent_seq7, sizeof independent_seq7);
    case '_': return upload(independent_seq14, sizeof independent_seq14);
    case '~': return upload(independent_seq15, sizeof independent_seq15);
    case '@': return upload(independent_seq16, sizeof independent_seq16);
    default: return false;
  }
}

// The tracker stops writing after a single pass through the fixed coordinate pages.
enum { IDS_REPLAY = 0x1d, IDS_PAGES = 134 };

static bool ids_page(unsigned row) {
  uint32_t state[2], words[32];
  if (row >= IDS_PAGES || !read_reg(0xb0, state, sizeof state) ||
      state[0] != 0x47534c45 || state[1] != IDS_PAGES * 16 ||
      !memory(0x800 + 128 * row, (uint8_t*)words, sizeof words)) return false;
  char line[300];
  int pos = snprintf(line, sizeof line, "I %u", row);
  for (unsigned i = 0; i < 32; ++i) pos += snprintf(line + pos, sizeof line - pos, " %08lx", words[i]);
  send_line(line);
  return true;
}

enum { MULTI_REPLAY = 0x1e };

static bool multi_ready(const uint32_t words[6]) {
  return words[0] == words[5] && (words[0] & 0x8000) && words[0] >> 16 == (words[4] & 0xffff);
}

// Log every burst so a replay can check both the retry decision and the payload.
static bool multi_read(int64_t rise, bool* active, uint32_t* scan) {
  uint32_t reads[4][6];
  int64_t start = esp_timer_get_time();
  for (unsigned attempt = 0; attempt < 4; ++attempt) {
    uint32_t* words = reads[attempt];
    if (!read_reg(0x80, words, sizeof reads[0])) return false;
    if (!multi_ready(words)) continue;
    int64_t end = esp_timer_get_time();
    char line[272];
    int pos;
    if (scan) *scan = words[4];
    if (active) {
      // A cancellation has zero screen records but still needs a clear report.
      *active = (words[0] & 0x1ff) != 0;
      pos = snprintf(line, sizeof line, "D %" PRId64 " %" PRId64 " %" PRId64, rise, start, end);
    } else {
      pos = snprintf(line, sizeof line, "M %" PRId64, end - start);
    }
    const char hex[] = "0123456789abcdef";
    for (unsigned i = 0; i <= attempt; ++i) {
      line[pos++] = ' ';
      const uint8_t* bytes = (const uint8_t*)reads[i];
      for (unsigned j = 0; j < sizeof reads[i]; ++j) {
        line[pos++] = hex[bytes[j] >> 4];
        line[pos++] = hex[bytes[j] & 15];
      }
    }
    line[pos] = 0;
    send_line(line);
    return true;
  }
  strcpy(error, "ERROR unstable multi-touch report");
  return false;
}

enum {
  DELIVERY_IDLE = 0x16, DELIVERY_TOUCH, DELIVERY_NORMAL, DELIVERY_MISSING,
  DELIVERY_TAPS = 0x09, DELIVERY_TAPS_MISSING = 0x20, DELIVERY_TAPS_SKIP = 0x7f,
  DELIVERY_SINGLE = (char)0x90, DELIVERY_SINGLE_MISSING = (char)0x91,
  DELIVERY_DELAY_UP = (char)0x92, DELIVERY_DELAY_DOWN = (char)0x93,
  DELIVERY_SINGLE_24 = (char)0x94, DELIVERY_DELAY_UP_24 = (char)0x95, DELIVERY_DELAY_DOWN_24 = (char)0x96
};

// Check the program and its advancing scan counter outside the timed interval.
static bool delivery_marker(uint32_t signature, bool start, unsigned active_ms) {
  uint32_t state[2];
  int64_t deadline = esp_timer_get_time() + 1500000;
  do {
    if (!read_reg(0xb0, state, sizeof state)) return false;
    if (state[0] == signature) break;
  } while (start && esp_timer_get_time() < deadline);
  if (state[0] != signature || !confirm_heartbeat(state)) return false;
  char line[64];
  int pos = snprintf(line, sizeof line, "%c %" PRId64 " %08lx %lu", start ? 'B' : 'E',
                     esp_timer_get_time(), state[0], state[1]);
  // Preserve the original markers on the 30 ms controls.
  if (active_ms != 30) snprintf(line + pos, sizeof line - pos, " %u", active_ms);
  send_line(line);
  return true;
}

static bool delivery_capture(char cmd) {
  // Reuse the same controller images and delay schedules in both runs.
  unsigned active_ms = 24;
  switch (cmd) {
    case DELIVERY_SINGLE_24: cmd = DELIVERY_SINGLE; break;
    case DELIVERY_DELAY_UP_24: cmd = DELIVERY_DELAY_UP; break;
    case DELIVERY_DELAY_DOWN_24: cmd = DELIVERY_DELAY_DOWN; break;
    default: active_ms = 30; break;
  }
  bool taps = cmd == DELIVERY_TAPS || cmd == DELIVERY_TAPS_MISSING || cmd == DELIVERY_TAPS_SKIP;
  bool sweep = cmd == DELIVERY_DELAY_UP || cmd == DELIVERY_DELAY_DOWN;
  bool single = sweep || cmd == DELIVERY_SINGLE || cmd == DELIVERY_SINGLE_MISSING;
  bool fixed = single || taps || cmd == DELIVERY_NORMAL || cmd == DELIVERY_MISSING;
  bool missing = cmd == DELIVERY_MISSING || cmd == DELIVERY_TAPS_MISSING;
  uint32_t signature = missing ? 0x47534c49 : fixed ? 0x47534c48 : 0x47534c47;
  uint32_t marker;
  if (!read_reg(0xb0, &marker, 4) || marker != 0x47534c31 || !halt()) return false;
  if (single) {
    signature = cmd == DELIVERY_SINGLE ? 0x47534c63 : 0x47534c64;
    if (!upload(single_clear, sizeof single_clear) ||
        (cmd != DELIVERY_SINGLE && !upload(silent_pages, sizeof silent_pages))) return false;
  } else if (fixed) {
    _Static_assert(sizeof combined_replay == sizeof combined_missing &&
                   sizeof delivery_inputs == 40 * 4 && sizeof tap_inputs == sizeof delivery_inputs,
                   "unexpected delivery image size");
    if (!upload(missing ? combined_missing : combined_replay, sizeof combined_replay) ||
        !indexed_table(taps ? tap_inputs : delivery_inputs, 24, 40, false)) return false;
  } else if (!upload(combined, sizeof combined)) {
    return false;
  }
  // Arm during calibration. The single-clear probe has only 16 baseline scans.
  if (!set(0xe0, 0, single ? 150 : 800) || !listen_gpio9(GPIO_INTR_POSEDGE) ||
      !delivery_marker(signature, true, active_ms)) return false;

  // The ESP32 owns the deadline. An idle wait returns no report and does no I2C.
  bool active = false;
  unsigned events = 0;
  uint32_t scan = 0;
  int64_t deadline = esp_timer_get_time() + (fixed ? 13000000 : cmd == DELIVERY_IDLE ? 10000000 : 45000000);
  while (esp_timer_get_time() < deadline) {
    edge_t edge;
    bool fired = xQueueReceive(edges, &edge, pdMS_TO_TICKS(active ? active_ms : 500)) == pdTRUE;
    if (overflow) {
      strcpy(error, "ERROR delivery queue overflow");
      return false;
    }
    if (!fired && !active) continue;
    // Delay only the timeout after the third active scan. Keep the tap
    // edge queued, even if the timeout itself reads that tap first.
    int64_t wake = 0;
    unsigned delay = 0;
    if (sweep && !fired && scan >= 27 && (scan - 27) % 8 == 0) {
      static const unsigned delays[] = {0, 1000, 2000, 2500, 3000, 3500, 4000, 5000};
      unsigned index = ((scan - 27) / 8) % 8;
      delay = delays[cmd == DELIVERY_DELAY_UP ? index : 7 - index];
      wake = esp_timer_get_time();
      if (delay) esp_rom_delay_us(delay);
    }
    // Each tap pair produces six edges: down, clear, down, down, down, clear.
    // Discard the first edge of each press without reading or arming a timeout.
    if (cmd == DELIVERY_TAPS_SKIP && fired && (events % 6 == 0 || events % 6 == 2)) {
      char line[32];
      snprintf(line, sizeof line, "K %" PRId64, edge.time);
      send_line(line);
    } else if (!multi_read(fired ? edge.time : 0, &active, &scan)) {
      return false;
    }
    if (wake) {
      // Keep USB logging out of the interval from timeout to I2C start.
      char line[48];
      snprintf(line, sizeof line, "W %" PRId64 " %u", wake, delay);
      send_line(line);
    }
    ++events;
    // Stop at the last release even if a timeout missed an inner clear.
    if (single) {
      if (scan >= 25 + 63 * 8 + 5 && !active) break;
    } else if (fixed && events == 32 * 12) break;
  }
  return delivery_marker(signature, false, active_ms);
}

enum { COMBINED_LIVE = 0x1c, COMBINED_REPLAY = 0x1f, COMBINED_ROWS = 134 };

typedef struct {
  uint32_t report[6], slot[3], peaks[4];
  int64_t end, rise, fall;
} combined_row_t;

static bool combined_start(char cmd) {
  _Static_assert(sizeof combined_inputs == 40 * 4, "unexpected combined inputs");
  uint32_t marker;
  if (!read_reg(0xb0, &marker, 4) || marker != 0x47534c31 || !halt()) return false;
  if (cmd == COMBINED_REPLAY) {
    if (!upload(combined_replay, sizeof combined_replay) ||
        !indexed_table(combined_inputs, 24, 40, false)) return false;
  } else if (!upload(combined, sizeof combined)) {
    return false;
  }
  // Arm during baseline collection, after the controller initializes GPIO9.
  if (!set(0xe0, 0, 800) || !listen_gpio9(GPIO_INTR_ANYEDGE)) return false;
  send_line("BASELINE");
  return true;
}

static void send_combined_row(const combined_row_t* r) {
  char line[208];
  int pos = snprintf(line, sizeof line, "C %" PRId64 " %" PRId64 " %" PRId64, r->end, r->rise, r->fall);
  for (unsigned i = 0; i < 6; ++i) pos += snprintf(line + pos, sizeof line - pos, " %08lx", r->report[i]);
  for (unsigned i = 0; i < 3; ++i) pos += snprintf(line + pos, sizeof line - pos, " %08lx", r->slot[i]);
  for (unsigned i = 0; i < 4; ++i) pos += snprintf(line + pos, sizeof line - pos, " %08lx", r->peaks[i]);
  send_line(line);
}

static bool candidate_heartbeat(void) {
  uint32_t state[2];
  if (!read_reg(0xb0, state, sizeof state) || state[0] != CANDIDATE_SIGNATURE ||
      !confirm_heartbeat(state)) return false;
  char line[64];
  snprintf(line, sizeof line, "H %" PRId64 " %08lx %lu", esp_timer_get_time(), state[0], state[1]);
  send_line(line);
  return true;
}

// Fixed timing runs buffer the entire run. Live gestures use two alternating
// slots and send the completed one while the controller waits for the next scan.
// On scan N+1 the previous slot includes the wait after the entire IRQ pulse.
static bool combined_capture(combined_row_t* rows, uint32_t signature, unsigned count, bool stream) {
  unsigned baseline = (signature == CANDIDATE_SIGNATURE || signature == SHORT_SIGNATURE || signature == SECOND_SIGNATURE ||
                       signature == BOUNDARY_SHORT_SIGNATURE ||
                       signature == BOUNDARY_PAIRED_SIGNATURE || signature == BOUNDARY_SECOND_SIGNATURE) ? 16 : 64;
  int64_t deadline = esp_timer_get_time() + 3500000;
  uint32_t marker;
  do {
    if (esp_timer_get_time() >= deadline) {
      strcpy(error, "ERROR combined startup timeout");
      return false;
    }
    if (!read_reg(0xb0, &marker, 4)) return false;
  } while (marker != signature);
  if (signature == CANDIDATE_SIGNATURE && !candidate_heartbeat()) return false;

  for (unsigned i = 0; i <= count; ++i) {
    deadline = esp_timer_get_time() + 100000;
    uint32_t words[6];
    do {
      if (esp_timer_get_time() >= deadline) {
        snprintf(error, sizeof error, "ERROR timeout waiting for scan %u", baseline + i + 1);
        return false;
      }
      if (!read_reg(0x80, words, sizeof words)) return false;
    } while (!multi_ready(words) || words[4] == baseline + i);
    if (words[4] != baseline + i + 1) {
      snprintf(error, sizeof error, "ERROR expected scan %u, read %lu", baseline + i + 1, words[4]);
      return false;
    }
    if (i < count) {
      combined_row_t* r = &rows[stream ? i % 2 : i];
      r->end = esp_timer_get_time();
      memcpy(r->report, words, sizeof words);
      r->rise = r->fall = 0;
      edge_t edge;
      while (xQueueReceive(edges, &edge, 0) == pdTRUE) {
        if (edge.level && !r->rise) r->rise = edge.time;
        else if (!edge.level && r->rise && !r->fall) r->fall = edge.time;
        else {
          strcpy(error, "ERROR unexpected GPIO9 edge");
          return false;
        }
      }
      if (overflow) return false;
    }
    if (i) {
      combined_row_t* r = &rows[stream ? (i - 1) % 2 : i - 1];
      unsigned base = 0x5400 + 320 * ((baseline + i) & 7);
      if (!memory(base + 296, (uint8_t*)r->peaks, sizeof r->peaks) ||
          !memory(base, (uint8_t*)r->slot, sizeof r->slot) || r->slot[0] != baseline + i) return false;
      if (stream) send_combined_row(r);
    }
  }
  if (signature == CANDIDATE_SIGNATURE) return candidate_heartbeat();
  return read_reg(0xb0, &marker, 4) && marker == signature;
}

enum { EIGHT_LONG = 0x01, EIGHT_FULL, EIGHT_SHORT };
enum { SECOND_LONG = 0x0e, SECOND_FULL, SECOND_SHORT };
enum { START_CENTER = 0x11, START_FULL, START_SHORT, START_HELD, START_WATCH };

enum { BOUNDARY_CMD = 0x07, BOUNDARY_ROWS = 24, BOUNDARY_WORDS = 16 + BOUNDARY_ROWS };
enum calibration { CAL_FULL, CAL_SHORT, CAL_PAIRED, CAL_SECOND, CAL_CANDIDATE };

// Index 0 is a quiet control. Indices 1..12 select two signal levels
// and six onsets relative to the first report. Repeat at report 17.
static void boundary_input(unsigned index, uint32_t* input) {
  if (!index) return;
  unsigned start, end, strength, repeat;
  if (index <= 12) {
    start = 12 + (index - 1) % 6;
    end = start + 4;
    strength = repeat = index <= 6 ? 400 : 220;
  } else {
    // Indices 13..28 hold through the first four reports, then repeat weakly.
    static const unsigned overlap[] = {4, 8, 9, 10, 12, 13, 14, 16};
    start = 16 - overlap[(index - 13) % 8];
    end = 20;
    strength = index <= 20 ? 400 : 220;
    repeat = 220;
  }
  for (unsigned i = start; i < end; ++i) input[i] = strength;
  for (unsigned i = 32; i < 36; ++i) input[i] = repeat;
}

// Every trial starts with a GPIO3 reset. Ignore reset transitions on GPIO9
// and arm again during the new baseline, before the first usable report.
static bool multi_start(char cmd, enum calibration mode, unsigned index) {
  bool eight = mode != CAL_FULL;
  _Static_assert(sizeof combined8 == sizeof combined && sizeof combined_second == sizeof combined,
                 "startup images must have equal page counts");
  if (edges && gpio_intr_disable(9) != ESP_OK) return false;
  int64_t reset = esp_timer_get_time();
  if (!prepare()) return false;
  int64_t prepared = esp_timer_get_time();
  uint32_t signature = eight ? SHORT_SIGNATURE : 0x47534c47;
  uint32_t input[BOUNDARY_WORDS] = {0};
  if (cmd == BOUNDARY_CMD) {
    _Static_assert(sizeof boundary == sizeof boundary8 && sizeof boundary == sizeof boundary_pair &&
                   sizeof boundary == sizeof boundary_second,
                   "boundary images must have equal page counts");
    signature = eight ? BOUNDARY_SHORT_SIGNATURE : BOUNDARY_SIGNATURE;
    const uint8_t* program = eight ? boundary8 : boundary;
    if (mode == CAL_PAIRED) {
      signature = BOUNDARY_PAIRED_SIGNATURE;
      program = boundary_pair;
    } else if (mode == CAL_SECOND) {
      signature = BOUNDARY_SECOND_SIGNATURE;
      program = boundary_second;
    }
    boundary_input(index, input);
    if (!upload(program, sizeof boundary) ||
        !set(0xf0, 24, 0) || !write_reg(0, (uint8_t*)input, 64) ||
        !write_reg(64, (uint8_t*)input + 64, 64) ||
        !set(0xf0, 25, 0) || !write_reg(0, (uint8_t*)input + 128, sizeof input - 128)) return false;
  } else if (mode == CAL_CANDIDATE) {
    _Static_assert(sizeof confirmed_retry == 37 * 129, "unexpected candidate page count");
    signature = CANDIDATE_SIGNATURE;
    if (!upload(confirmed_retry, sizeof confirmed_retry)) return false;
  } else if (mode == CAL_SECOND) {
    signature = SECOND_SIGNATURE;
    if (!upload(combined_second, sizeof combined_second)) return false;
  } else if (!upload(eight ? combined8 : combined, sizeof combined)) return false;
  int64_t uploaded = esp_timer_get_time();
  if (!set(0xe0, 0, eight ? 150 : 800)) return false;
  if (edges) {
    xQueueReset(edges);
    overflow = false;
    if (gpio_intr_enable(9) != ESP_OK) return false;
  } else if (!listen_gpio9(GPIO_INTR_ANYEDGE)) return false;

  char line[160];
  snprintf(line, sizeof line, "T %" PRId64 " %" PRId64 " %" PRId64, reset, prepared, uploaded);
  send_line(line);
  combined_row_t pair[2];
  unsigned count = mode == CAL_CANDIDATE ? 1512 : cmd == BOUNDARY_CMD ? BOUNDARY_ROWS :
                   cmd == START_FULL ? 1025 : cmd == START_SHORT ? 96 :
                   cmd == START_CENTER ? 1512 : 864;
  if (!combined_capture(pair, signature, count, true)) return false;
  if (cmd == BOUNDARY_CMD) {
    uint32_t consumed[BOUNDARY_WORDS];
    if (!memory(0xc00, (uint8_t*)consumed, sizeof consumed)) return false;
    for (unsigned i = 0; i < BOUNDARY_WORDS; ++i) {
      if (~consumed[i] != input[i]) {
        snprintf(error, sizeof error, "ERROR boundary input mismatch at %u", i);
        return false;
      }
    }
    snprintf(line, sizeof line, "B %08" PRIx32 " %u", signature, index);
    send_line(line);
  }
  if (cmd == START_HELD || cmd == START_CENTER) {
    // The correction buffer is only initialized on a committed lift.
    uint32_t commit = pair[(count - 1) % 2].slot[2] >> 16;
    if (!commit || commit == 0xffff) {
      strcpy(error, "ERROR no lift correction during held start");
      return false;
    }
    uint32_t changes[14];
    if (!memory(0x3400, (uint8_t*)changes, sizeof changes)) return false;
    // Only committed entries are meaningful. Replay checks the commit scan.
    if (!changes[0] || changes[0] > 12 || changes[0] > changes[1] || changes[1] > 13) {
      strcpy(error, "ERROR invalid lift counts");
      return false;
    }
    unsigned n = changes[1] == 13 ? changes[0] : changes[1];
    int pos = snprintf(line, sizeof line, "+ %lu %lu", changes[0], changes[1]);
    for (unsigned i = 0; i < n; ++i)
      pos += snprintf(line + pos, sizeof line - pos, " %08lx", changes[i + 2]);
    send_line(line);
  }
  // Distinguish two eight-sample programs with the same first scan in saved logs.
  if (signature == SECOND_SIGNATURE) {
    snprintf(line, sizeof line, "END %08" PRIx32, signature);
    send_line(line);
  } else send_line("END");
  return true;
}

// Keep the same baseline after the full startup test. Never clear the IRQ
// queue between intervals, including while USB is returning the heartbeat.
static bool multi_watch(void) {
  edge_t edge;
  bool fired = xQueueReceive(edges, &edge, pdMS_TO_TICKS(2000)) == pdTRUE;
  uint32_t state[2];
  if (!read_reg(0xb0, state, sizeof state) || !confirm_heartbeat(state)) return false;
  int64_t now = esp_timer_get_time();
  if (fired || overflow || uxQueueMessagesWaiting(edges)) {
    strcpy(error, "ERROR unexpected GPIO9 activity during idle");
    return false;
  }
  char line[64];
  snprintf(line, sizeof line, "H %" PRId64 " %08lx %lu", now, state[0], state[1]);
  send_line(line);
  return true;
}

static bool combined_row(unsigned row, char tag) {
  static combined_row_t rows[COMBINED_ROWS];
  uint32_t signature = tag == COMBINED_LIVE ? 0x47534c47 : 0x47534c48;
  if (row >= COMBINED_ROWS || (!row && !combined_capture(rows, signature, COMBINED_ROWS, false))) return false;
  const combined_row_t* r = &rows[row];
  send_combined_row(r);
  return true;
}

void app_main(void) {
  usb_serial_jtag_driver_config_t cfg = {.tx_buffer_size = 4096, .rx_buffer_size = 256};
  ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&cfg));
  bool ready = board(), scanning = false;
  unsigned row = 16, trial = 0, first = 0, quiet_fixture = 0;
  char tag = 0;
  for (;;) {
    char cmd;
    bool quit = usb_serial_jtag_read_bytes(&cmd, 1, pdMS_TO_TICKS(120000)) != 1 || cmd == 'Q';
    if (drift_queue && (quit || cmd != '/')) {
      tag = 0;
      if (!drift_stop() && !quit) {
        send_line(error);
        continue;
      }
    }
    if (quit) {
      if (edges) gpio_intr_disable(9);
      if (ready) gpio_set_level(3, 0);
      send_line("STOP");
      usb_serial_jtag_wait_tx_done(pdMS_TO_TICKS(200));
      return;
    }
    if (!ready) {
      send_line("NOT_A4");
      continue;
    }
    bool ok = false;
    if (!drift_queue) strcpy(error, "ERROR");
    switch (cmd) {
      case '?':
        send_line("A4");
        continue;
      case HELD_DISTANT:
      case HELD_GRID:
      case HELD_EIGHT:
      case HELD_SECOND:
      case HELD_NEIGHBORHOOD:
      case 'P':
      case '.':
      case '#':
      case '|':
      case '{':
      case '(': {
        tag = 0;
        scanning = false;
        unsigned fixture = 0;
        if (cmd == HELD_DISTANT) {
          char selection;
          if (usb_serial_jtag_read_bytes(&selection, 1, pdMS_TO_TICKS(200)) != 1) break;
          if (selection >= 'a' && selection <= 'j') {
            fixture = selection - 'a';
            cmd = HELD_SINGLE;
          } else if (selection >= 'k' && selection <= 'z') {
            fixture = selection - 'k';
            cmd = HELD_RISE;
          } else if (selection >= '0' && selection <= '7') {
            fixture = selection - '0';
            cmd = HELD_SECONDARY;
          } else if (selection >= '!' && selection <= '(') {
            fixture = selection - '!';
            cmd = HELD_MARGIN;
          } else if (selection >= ')' && selection <= '/') {
            fixture = selection - ')';
            cmd = HELD_RETRY;
          } else if (selection >= 'T' && selection <= 'T' + 8) {
            quiet_fixture = fixture = selection - 'T';
            cmd = HELD_QUIET;
          } else if (selection == 'R') {
            cmd = HELD_RETRY_LIVE;
          } else if (selection == 'M') {
            cmd = HELD_MARGIN_LIVE;
          } else if (selection == 'S') {
            cmd = HELD_LIVE_PAIRS;
          } else if (selection != 'L') {
            if (selection < 'A' || selection > 'H') break;
            fixture = selection - 'A';
            cmd = HELD_INJECTED;
          }
        }
        if (held_grid(cmd) && !grid_reader) {
          i2c_device_config_t cfg = {.device_address = 0x40, .scl_speed_hz = 400000};
          if (i2c_master_bus_add_device(bus, &cfg, &grid_reader) != ESP_OK) break;
        }
        row = held_first(cmd);
        first = 70 - held_width(cmd) / 2;
        ok = held_start(cmd, first, 0, fixture);
        if (ok) tag = cmd;
        break;
      }
      case HELD_REFERENCE: {
        // The untouched startup sums are immutable. Read the selected rows
        // before resetting, then retire this ring rather than skipping scans.
        char band;
        uint32_t state[3];
        if (usb_serial_jtag_read_bytes(&band, 1, pdMS_TO_TICKS(200)) != 1 ||
            band < 'A' || band > 'K' || tag != HELD_NEIGHBORHOOD) break;
        tag = 0;
        first = 10 * (band - 'A');
        ok = read_reg(0xb0, state, sizeof state) && state[0] == SECOND_SIGNATURE &&
             held_sums(HELD_NEIGHBORHOOD, first, state[2], 'r');
        if (ok) tag = HELD_REFERENCE;
        break;
      }
      case HELD_FOLLOW:
        if (tag != HELD_REFERENCE) break;
        tag = 0;
        row = held_first(HELD_NEIGHBORHOOD);
        ok = held_start(HELD_NEIGHBORHOOD, first, 'f', 0);
        if (ok) tag = HELD_NEIGHBORHOOD;
        break;
      case ')': {
        i2c_master_dev_handle_t normal = touch;
        if (tag == HELD_NEIGHBORHOOD) {
          if (!neighborhood_reader) {
            i2c_device_config_t cfg = {.device_address = 0x40, .scl_speed_hz = 200000};
            if (i2c_master_bus_add_device(bus, &cfg, &neighborhood_reader) != ESP_OK) break;
          }
          touch = neighborhood_reader;
        }
        if (held_grid(tag)) touch = grid_reader;
        if (tag == HELD_QUIET && row == quiet_stop(quiet_fixture) + 1) {
          ok = quiet_readback(quiet_fixture);
          tag = 0;
        } else {
          ok = held_signature(tag) && held_frame(row, tag, first);
        }
        touch = normal;
        if (ok) ++row;
        break;
      }
      case BOUNDARY_CMD: {
        tag = 0;
        scanning = false;
        uint8_t selector;
        if (usb_serial_jtag_read_bytes(&selector, 1, pdMS_TO_TICKS(500)) == 1) {
          if (selector >= 'a' && selector <= 'z') {
            unsigned trial_index = selector - 'a';
            ok = multi_start(cmd, (trial_index & 1) ? CAL_SHORT : CAL_FULL, trial_index / 2);
          } else if (selector >= 'A' && selector <= 'M') {
            ok = multi_start(cmd, CAL_PAIRED, selector - 'A');
          } else if (selector == 'N') {
            ok = multi_start(cmd, CAL_SECOND, 0);
          } else if (selector >= 0x21 && selector <= 0x40) {
            unsigned trial_index = selector - 0x21;
            ok = multi_start(cmd, (trial_index & 1) ? CAL_SECOND : CAL_PAIRED, 13 + trial_index / 2);
          }
        }
        break;
      }
      case 0:  // Uninstrumented reader candidate, same capture for idle and gestures.
        tag = 0;
        scanning = false;
        ok = multi_start(cmd, CAL_CANDIDATE, 0);
        break;
      case EIGHT_LONG:
      case EIGHT_FULL:
      case EIGHT_SHORT:
      case SECOND_LONG:
      case SECOND_FULL:
      case SECOND_SHORT:
      case START_CENTER:
      case START_FULL:
      case START_SHORT:
      case START_HELD: {
        tag = 0;
        scanning = false;
        enum calibration mode = CAL_FULL;
        char trial_mode = cmd;
        if (cmd <= EIGHT_SHORT) {
          mode = CAL_SHORT;
          trial_mode = cmd - EIGHT_LONG + START_CENTER;
        } else if (cmd <= SECOND_SHORT) {
          mode = CAL_SECOND;
          trial_mode = cmd - SECOND_LONG + START_CENTER;
        }
        ok = multi_start(trial_mode, mode, 0);
        if (ok) tag = trial_mode;
        break;
      }
      case START_WATCH:
        ok = tag == START_FULL && multi_watch();
        break;
      case DELIVERY_IDLE:
      case DELIVERY_TOUCH:
      case DELIVERY_NORMAL:
      case DELIVERY_MISSING:
      case DELIVERY_TAPS:
      case DELIVERY_TAPS_MISSING:
      case DELIVERY_TAPS_SKIP:
      case DELIVERY_SINGLE:
      case DELIVERY_SINGLE_MISSING:
      case DELIVERY_DELAY_UP:
      case DELIVERY_DELAY_DOWN:
      case DELIVERY_SINGLE_24:
      case DELIVERY_DELAY_UP_24:
      case DELIVERY_DELAY_DOWN_24:
        tag = 0;
        scanning = false;
        ok = delivery_capture(cmd);
        break;
      case COMBINED_LIVE:
      case COMBINED_REPLAY:
        tag = 0;
        scanning = false;
        row = 0;
        ok = combined_start(cmd);
        if (ok) tag = cmd;
        break;
      case MULTI_REPLAY: {
        _Static_assert(sizeof multi_inputs == 2 * 129, "unexpected multi-touch inputs");
        tag = 0;
        scanning = false;
        uint32_t marker;
        ok = read_reg(0xb0, &marker, 4) && marker == 0x47534c31 && halt() &&
             upload(multi, sizeof multi) && upload(multi_inputs, sizeof multi_inputs) &&
             set(0xe0, 0, 100) && status();
        if (ok) tag = cmd;
        break;
      }
      case IDS_REPLAY: {
        _Static_assert(sizeof ids_inputs == IDS_PAGES * 129, "unexpected tracking inputs");
        tag = 0;
        scanning = false;
        row = 0;
        uint32_t marker;
        ok = read_reg(0xb0, &marker, 4) && marker == 0x47534c31 && halt() &&
             upload(ids, sizeof ids) && upload(ids_inputs, sizeof ids_inputs) &&
             set(0xe0, 0, 200) && status();
        if (ok) tag = cmd;
        break;
      }
      case ';': {
        // Run the fixed scan-budget probe only after the independent counter.
        tag = 0;
        scanning = false;
        row = 0;
        uint32_t marker;
        ok = read_reg(0xb0, &marker, 4) && marker == 0x47534c31 && halt() &&
             upload(budget, sizeof budget) && set(0xe0, 0, 1400) && status();
        if (ok) tag = ';';
        break;
      }
      case ',': {
        uint32_t marker, words[4];
        if (tag != ';' || row >= 144 || !read_reg(0xb0, &marker, 4) || marker != 0x47534c40 ||
            !memory(0x3800 + 16 * row, (uint8_t*)words, sizeof words)) break;
        char line[64];
        snprintf(line, sizeof line, ", %lu %lu %08lx %08lx", words[0], words[1], words[2], words[3]);
        send_line(line);
        ++row;
        continue;
      }
      case '*':
        tag = 0;
        scanning = false;
        ok = boot_trial(trial++);
        break;
      case 'C':
        row = 16;
        tag = 0;
        scanning = false;
        ok = prepare() && upload_and_restart(counter, sizeof counter) && status();
        break;
      case '0':
      case '-':
      case 'K':
      case ':':
      case '=':
      case '_':
      case '~':
      case '@':
      case '9':
      case '[':
      case ']':
      case '\'':
      case 'J':
      case SHORT_BEZEL:
      case '+':
      case '}':
      case '>':
      case DUAL_LIVE:
      case DUAL_REPLAY:
      case '"':
      case '!':
      case 'U': {
        // Only replace the independent counter. Start each diagnostic once.
        uint32_t signature;
        if (!read_reg(0xb0, &signature, sizeof signature) || signature != 0x47534c31) break;
        row = 16;
        tag = 0;
        if (!halt()) break;
        if (cmd == '>' || cmd == '[' || cmd == ']' || cmd == '}') {
          // Two warm-up scans, then 32 baseline samples from each buffer.
          _Static_assert(sizeof independent_coordinates == sizeof irq_periodic &&
                         sizeof independent_coordinates == sizeof irq_touch &&
                         sizeof independent_coordinates == sizeof irq_missing, "IRQ page count differs");
          const uint8_t* image = independent_coordinates;
          if (cmd == '[') image = irq_periodic;
          if (cmd == ']') image = irq_touch;
          if (cmd == '}') image = irq_missing;
          ok = upload(image, sizeof independent_coordinates) && set(0xe0, 0, 1400);
        } else if (cmd == DUAL_LIVE || cmd == DUAL_REPLAY) {
          _Static_assert(sizeof dual == sizeof dual_replay && sizeof dual_inputs == 36 * 129,
                         "unexpected dual program or input size");
          ok = cmd == DUAL_LIVE ? upload(dual, sizeof dual) :
               upload(dual_replay, sizeof dual_replay) && upload(dual_inputs, sizeof dual_inputs);
          ok = ok && set(0xe0, 0, 1400);
        } else if (cmd == '"') {
          ok = upload(live_peaks, sizeof live_peaks) && set(0xe0, 0, 1400);
        } else if (cmd == '\'') {
          ok = upload(rollover, sizeof rollover) && set(0xe0, 0, 50);
        } else if (cmd == SHORT_BEZEL) {
          // Wait for scan 17, leaving time to check B4 before block one ends at 80.
          ok = upload(bezel8, sizeof bezel8) && set(0xe0, 0, 450);
        } else if (cmd == '+' || cmd == 'J') {
          ok = cmd == 'J' ? upload(bezel, sizeof bezel) : upload(drift, sizeof drift);
          ok = ok && set(0xe0, 0, 1400);
        } else if (cmd == '!') {
          // The signature follows three scan intervals (about 56 ms on the Lite).
          ok = upload(independent_touch, sizeof independent_touch) && set(0xe0, 0, 100);
        } else if (cmd == 'U') {
          ok = upload(setup, sizeof setup) && set(0xe0, 0, 50);
        } else {
          ok = upload_independent(cmd) && set(0xe0, 0, 50) &&
               complete(0x4e80, MAP_ROWS * MAP_WORDS * sizeof(uint32_t));
        }
        ok = ok && status();
        if (ok) {
          if (cmd == 'U' || is_word_map(cmd)) row = 0;
          tag = cmd;
        }
        break;
      }
      case 'N':
      case 'V':
      case 'D':
      case 'E':
      case 'W':
      case 'X':
      case 'Y':
      case 'Z':
      case '1' ... '8':
      case SWEEP_FIRST ... SWEEP_LAST:
#if HAVE_SCAN
        scanning = false;
        ok = start_trace(cmd);
        row = ok ? 0 : 16;
        tag = cmd == 'D' || cmd == 'E' ? 'J' : cmd;
        break;
#endif
      case 'I':
      case 'G':
      case 'F':
      case 'L':
      case 'O':
#if HAVE_SCAN
        row = 16;
        tag = 0;
        scanning = false;
        if (cmd == 'O') {
          ok = prepare() && upload_and_restart(scan, sizeof scan) && status();
          scanning = ok;
        } else if (cmd == 'I') {
          // Baseline after the counter. Skip the dispatch table and load only our two pages.
          _Static_assert(sizeof settings == 2 * 129, "expected dispatch page and register sampler");
          ok = prepare() && upload(settings + 129, 129) && upload_and_restart(restart_probe, sizeof restart_probe) &&
               status();
          if (ok) {
            row = 0;
            tag = 'I';
          }
        } else {
          // Only the live modes replace the dispatch page before releasing the core.
          const uint8_t* pages = cmd == 'G' ? settings : (cmd == 'F' ? live_first : live_last);
          _Static_assert(sizeof settings == sizeof live_first, "different sampler page counts");
          _Static_assert(sizeof live_first == sizeof live_last, "different live page counts");
          ok = prepare() && upload(scan, sizeof scan) && upload_and_restart(pages, sizeof live_first) && status();
          if (ok) {
            row = 0;
            tag = cmd == 'G' ? 'G' : 'L';
          }
        }
#else
        send_line("ERROR rebuild with a local OEM backup to capture");
        continue;
#endif
        break;
      case '/':
        if (tag == '\'') {
          ok = rollover_sample();
          break;
        }
        if (!drift_marker(tag)) break;
        if (drift_queue || drift_begin(drift_marker(tag))) {
          ok = drift_send();
          if (!ok) {
            if (drift_stop()) strcpy(error, "ERROR drift USB timeout");
            tag = 0;
          }
        }
        break;
      case '^':
        ok = (scanning || tag == '>' || tag == '[' || tag == ']') && irq_sample();
        break;
      case '%':
        ok = (tag == '>' || tag == '[' || tag == '}' || tag == ']') && wake_batch(tag);
        break;
      case '$':
        if (wake_index >= wake_count) break;
        send_line(wake_rows[wake_index++]);
        continue;
      case '&':
        ok = (tag == ']' || tag == '}') && coordinates(cmd);
        break;
      case '<':
        ok = tag == '>' && coordinates(cmd);
        break;
      case 0x1a:  // 15-second clear control
      case 0x1b: {  // 90-second live gestures
        if (tag != COMBINED_LIVE || row) break;
        tag = 0;
        combined_row_t pair[2];
        ok = combined_capture(pair, 0x47534c47, cmd == 0x1a ? 810 : 4860, true);
        if (ok) send_line("END");
        break;
      }
      case 'R':
        if (tag == COMBINED_LIVE || tag == COMBINED_REPLAY) {
          ok = combined_row(row, tag);
          if (ok) ++row;
        } else if (tag == MULTI_REPLAY) {
          ok = multi_read(0, NULL, NULL);
        } else if (tag == IDS_REPLAY) {
          ok = ids_page(row);
          if (ok) ++row;
        } else if (tag == '>' || tag == '"' || tag == DUAL_LIVE || tag == DUAL_REPLAY) {
          ok = coordinates(tag == '>' ? cmd : tag);
        } else {
          ok = snapshot(row, tag);
          if (ok) ++row;
        }
        break;
#if HAVE_SCAN
      case 'T':
        // A restart needs the register sampler in RAM and all live rows read out.
        if (tag != 'G' || row != 16) break;
        tag = 0;
        ok = handoff(restart_probe, sizeof restart_probe);
        if (ok) {
          row = 0;
          tag = 'P';
        }
        break;
      case 'H':
        ok = scanning && handoff(monitor, sizeof monitor);
        scanning = false;
        break;
      case 'M':
        ok = observe();
        break;
#endif
      case 'S':
        ok = status();
        break;
      case 'A':
      case 'B':
        ok = (scanning || tag == '!') && frame(cmd == 'A' ? 0x5f80 : 0x60c0, tag == '!');
        break;
      default:
        continue;
    }
    if (!ok) send_line(error);
  }
}

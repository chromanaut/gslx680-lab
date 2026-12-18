idf_component_register(SRCS "probe.c" PRIV_REQUIRES esp_driver_gpio esp_driver_i2c esp_driver_usb_serial_jtag esp_timer esp_hal_usb spi_flash esp_mm
                       PRIV_INCLUDE_DIRS "${CMAKE_BINARY_DIR}")
if(NOT CONFIG_APP_BUILD_TYPE_PURE_RAM_APP OR NOT CONFIG_IDF_TARGET_ESP32S3)
    message(FATAL_ERROR "This probe requires a pure RAM build for the ESP32-S3")
endif()

# IDF 6.1 calls the flash cache suspend/resume hooks during light sleep
# but leaves their implementations out of pure RAM builds on ESP32-S3.
idf_build_get_property(idf_path IDF_PATH)
target_sources(${COMPONENT_LIB} PRIVATE
               "${idf_path}/components/spi_flash/cache_utils.c"
               "${idf_path}/components/esp_mm/esp_cache_utils.c"
               "${idf_path}/components/hal/cache_hal.c")

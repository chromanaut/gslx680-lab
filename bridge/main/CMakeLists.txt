idf_component_register(SRCS "probe.c" PRIV_REQUIRES esp_driver_gpio esp_driver_i2c esp_driver_usb_serial_jtag esp_timer
                       PRIV_INCLUDE_DIRS "${CMAKE_BINARY_DIR}")
if(NOT CONFIG_APP_BUILD_TYPE_PURE_RAM_APP OR NOT CONFIG_IDF_TARGET_ESP32S3)
    message(FATAL_ERROR "This probe requires a pure RAM build for the ESP32-S3")
endif()

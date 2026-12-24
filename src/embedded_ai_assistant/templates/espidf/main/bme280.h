#pragma once

#include "driver/i2c_master.h"

#define BME280_CHIP_ID 0x60

i2c_master_dev_handle_t bme280_attach(i2c_master_bus_handle_t bus, uint8_t address);
esp_err_t bme280_read_id(i2c_master_dev_handle_t sensor, uint8_t *id);

#include "bme280.h"

i2c_master_dev_handle_t bme280_attach(i2c_master_bus_handle_t bus, uint8_t address)
{
    const i2c_device_config_t config = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = address,
        .scl_speed_hz = 100000,
    };
    i2c_master_dev_handle_t sensor = NULL;
    ESP_ERROR_CHECK(i2c_master_bus_add_device(bus, &config, &sensor));
    return sensor;
}

esp_err_t bme280_read_id(i2c_master_dev_handle_t sensor, uint8_t *id)
{
    const uint8_t reg = 0xD0;
    return i2c_master_transmit_receive(sensor, &reg, 1, id, 1, 100);
}

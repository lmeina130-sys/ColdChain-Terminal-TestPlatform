#ifndef COLDCHAIN_CORE_H
#define COLDCHAIN_CORE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Return values: positive payload length on success; 0 or negative on failure. */
int cc_dht11_checksum_valid(const uint8_t data[5]);
int cc_dht11_values_valid(uint8_t temperature_c, uint8_t humidity_percent);

/*
 * Parse a NMEA RMC sentence (GNRMC/GPRMC).
 * Coordinates are returned as signed decimal degrees with six decimals.
 * Returns 1 on success and 0 on invalid/no-fix input.
 * A checksum is verified when '*HH' is present; checksum-less sentences are accepted.
 */
int cc_parse_rmc(const char *sentence,
                 char *latitude_out, size_t latitude_capacity,
                 char *longitude_out, size_t longitude_capacity);

/*
 * Build the TCP key-value frame used by the test platform and patched firmware.
 * latitude/longitude must both be empty or both be valid decimal coordinates.
 * The output includes the '&end=1' frame terminator.
 * Returns frame length on success, negative value on error.
 */
int cc_build_frame(char *out, size_t out_capacity,
                   const char *latitude, const char *longitude,
                   uint8_t temperature_c, uint8_t humidity_percent,
                   uint32_t packet_id, const char *device_id,
                   const char *device_key);

#ifdef __cplusplus
}
#endif
#endif

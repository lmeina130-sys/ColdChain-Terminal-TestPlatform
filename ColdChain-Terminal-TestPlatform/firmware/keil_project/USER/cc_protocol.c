#include "coldchain_core.h"

#include <stdio.h>
#include <string.h>

#define RMC_BUFFER_SIZE 160
#define FIELD_COUNT 7
#define MICRO 1000000L

static int is_digit_char(char c)
{
    return c >= '0' && c <= '9';
}

static int hex_value(char c)
{
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    return -1;
}

static int safe_token(const char *s)
{
    size_t i, n;
    if (s == NULL) return 0;
    n = strlen(s);
    if (n == 0 || n > 48) return 0;
    for (i = 0; i < n; ++i) {
        char c = s[i];
        if (!((c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
              (c >= '0' && c <= '9') || c == '_' || c == '-')) return 0;
    }
    return 1;
}

static int verify_optional_checksum(const char *sentence, const char **star_out)
{
    const char *star;
    const char *p;
    int hi, lo;
    unsigned char checksum = 0;

    if (sentence == NULL || sentence[0] != '$') return 0;
    star = strchr(sentence, '*');
    if (star_out != NULL) *star_out = star;
    if (star == NULL) return 1;
    if (star[1] == '\0' || star[2] == '\0') return 0;
    hi = hex_value(star[1]);
    lo = hex_value(star[2]);
    if (hi < 0 || lo < 0) return 0;
    if (star[3] != '\0' && star[3] != '\r' && star[3] != '\n') return 0;
    for (p = sentence + 1; p < star; ++p) checksum ^= (unsigned char)*p;
    return checksum == (unsigned char)((hi << 4) | lo);
}

/* Parse NMEA ddmm.mmmm / dddmm.mmmm into signed micro-degrees. */
static int parse_nmea_coordinate(const char *text, int degree_digits,
                                 char hemisphere, int max_degrees,
                                 long *micro_degrees)
{
    size_t i, integer_digits = 0, fraction_digits = 0;
    long whole = 0, fraction = 0, degrees, minutes_scaled;
    int seen_dot = 0;
    long value;

    if (text == NULL || micro_degrees == NULL) return 0;
    if (text[0] == '\0') return 0;

    for (i = 0; text[i] != '\0'; ++i) {
        char c = text[i];
        if (c == '.') {
            if (seen_dot) return 0;
            seen_dot = 1;
            continue;
        }
        if (!is_digit_char(c)) return 0;
        if (!seen_dot) {
            if (integer_digits >= 5) return 0;
            whole = whole * 10L + (long)(c - '0');
            ++integer_digits;
        } else {
            if (fraction_digits >= 6) return 0;
            fraction = fraction * 10L + (long)(c - '0');
            ++fraction_digits;
        }
    }
    if (integer_digits != (size_t)(degree_digits + 2)) return 0;
    if (fraction_digits == 0) return 0;
    while (fraction_digits < 6) {
        fraction *= 10L;
        ++fraction_digits;
    }

    degrees = whole / 100L;
    /* The final two integer digits are minutes. */
    minutes_scaled = (whole % 100L) * MICRO + fraction;
    if (minutes_scaled >= 60L * MICRO) return 0;
    if (degrees > max_degrees) return 0;
    if (degrees == max_degrees && minutes_scaled != 0) return 0;

    value = degrees * MICRO + (minutes_scaled + 30L) / 60L;
    if (hemisphere == 'S' || hemisphere == 'W') value = -value;
    else if (hemisphere != 'N' && hemisphere != 'E') return 0;
    *micro_degrees = value;
    return 1;
}

static int format_micro_degrees(long value, char *out, size_t capacity)
{
    unsigned long absolute_value;
    int n;
    if (out == NULL || capacity == 0) return 0;
    absolute_value = (unsigned long)(value < 0 ? -value : value);
    n = snprintf(out, capacity, "%s%lu.%06lu",
                 value < 0 ? "-" : "",
                 absolute_value / (unsigned long)MICRO,
                 absolute_value % (unsigned long)MICRO);
    return n > 0 && (size_t)n < capacity;
}

static int parse_decimal_coordinate(const char *text, int is_latitude)
{
    size_t i, integer_digits = 0, fraction_digits = 0;
    long whole = 0, fraction = 0;
    int negative = 0, seen_dot = 0, max_degrees = is_latitude ? 90 : 180;
    if (text == NULL || text[0] == '\0') return 0;
    i = 0;
    if (text[i] == '-') { negative = 1; ++i; }
    else if (text[i] == '+') { ++i; }
    for (; text[i] != '\0'; ++i) {
        char c = text[i];
        if (c == '.') {
            if (seen_dot) return 0;
            seen_dot = 1;
            continue;
        }
        if (!is_digit_char(c)) return 0;
        if (!seen_dot) {
            if (integer_digits >= 3) return 0;
            whole = whole * 10L + (long)(c - '0');
            ++integer_digits;
        } else {
            if (fraction_digits >= 6) return 0;
            fraction = fraction * 10L + (long)(c - '0');
            ++fraction_digits;
        }
    }
    if (integer_digits == 0) return 0;
    while (fraction_digits < 6) { fraction *= 10L; ++fraction_digits; }
    if (whole > max_degrees || (whole == max_degrees && fraction != 0)) return 0;
    (void)negative;
    return 1;
}

int cc_dht11_checksum_valid(const uint8_t data[5])
{
    uint8_t sum;
    if (data == NULL) return 0;
    sum = (uint8_t)(data[0] + data[1] + data[2] + data[3]);
    return sum == data[4];
}

int cc_dht11_values_valid(uint8_t temperature_c, uint8_t humidity_percent)
{
    /* The supplied DHT11 driver documents 0..50 C and 20..90 %RH. */
    return temperature_c <= 50 && humidity_percent >= 20 && humidity_percent <= 90;
}

int cc_parse_rmc(const char *sentence,
                 char *latitude_out, size_t latitude_capacity,
                 char *longitude_out, size_t longitude_capacity)
{
    char work[RMC_BUFFER_SIZE];
    char *fields[FIELD_COUNT];
    char *p;
    const char *end;
    const char *star;
    size_t length, count = 1;
    long latitude_micro, longitude_micro;

    if (sentence == NULL || latitude_out == NULL || longitude_out == NULL ||
        latitude_capacity == 0 || longitude_capacity == 0) return 0;
    latitude_out[0] = '\0';
    longitude_out[0] = '\0';
    if (sentence[0] != '$' || !verify_optional_checksum(sentence, &star)) return 0;

    end = strchr(sentence, '\r');
    if (end == NULL) end = strchr(sentence, '\n');
    if (end == NULL) end = sentence + strlen(sentence);
    if (star != NULL && star < end) end = star;
    length = (size_t)(end - sentence);
    if (length < 10 || length >= sizeof(work)) return 0;
    memcpy(work, sentence, length);
    work[length] = '\0';

    fields[0] = work + 1;
    for (p = work + 1; *p != '\0'; ++p) {
        if (*p == ',') {
            *p = '\0';
            if (count < FIELD_COUNT) fields[count++] = p + 1;
            else break;
        }
    }
    if (count < FIELD_COUNT) return 0;
    if (strcmp(fields[0], "GNRMC") != 0 && strcmp(fields[0], "GPRMC") != 0) return 0;
    if (strcmp(fields[2], "A") != 0) return 0; /* V = void / no valid fix */
    if (strlen(fields[4]) != 1 || strlen(fields[6]) != 1) return 0;

    if (!parse_nmea_coordinate(fields[3], 2, fields[4][0], 90, &latitude_micro) ||
        !parse_nmea_coordinate(fields[5], 3, fields[6][0], 180, &longitude_micro)) return 0;
    if (!format_micro_degrees(latitude_micro, latitude_out, latitude_capacity) ||
        !format_micro_degrees(longitude_micro, longitude_out, longitude_capacity)) {
        latitude_out[0] = '\0';
        longitude_out[0] = '\0';
        return 0;
    }
    return 1;
}

int cc_build_frame(char *out, size_t out_capacity,
                   const char *latitude, const char *longitude,
                   uint8_t temperature_c, uint8_t humidity_percent,
                   uint32_t packet_id, const char *device_id,
                   const char *device_key)
{
    int n;
    int no_gps;
    if (out == NULL || out_capacity == 0 || latitude == NULL || longitude == NULL) return -1;
    out[0] = '\0';
    if (!safe_token(device_id) || !safe_token(device_key)) return -2;
    if (!cc_dht11_values_valid(temperature_c, humidity_percent)) return -3;
    no_gps = latitude[0] == '\0' && longitude[0] == '\0';
    if (!no_gps) {
        if (latitude[0] == '\0' || longitude[0] == '\0') return -4;
        if (!parse_decimal_coordinate(latitude, 1) || !parse_decimal_coordinate(longitude, 0)) return -4;
    }
    n = snprintf(out, out_capacity,
                 "latitude=%s&longitude=%s&TEMP=%u&HUMI=%u&ID=%lu&number=%s&key=%s&end=1",
                 latitude, longitude,
                 (unsigned int)temperature_c, (unsigned int)humidity_percent,
                 (unsigned long)packet_id, device_id, device_key);
    if (n < 0 || (size_t)n >= out_capacity) {
        out[0] = '\0';
        return -5;
    }
    return n;
}

#include "coldchain_core.h"
#ifdef NDEBUG
#undef NDEBUG
#endif
#include <assert.h>
#include <stdio.h>
#include <string.h>

static void test_dht_checksum_and_range(void)
{
    uint8_t good[5] = {65, 0, 4, 0, 69};
    uint8_t bad[5] = {65, 0, 4, 0, 68};
    assert(cc_dht11_checksum_valid(good));
    assert(!cc_dht11_checksum_valid(bad));
    assert(!cc_dht11_checksum_valid(NULL));
    assert(cc_dht11_values_valid(0, 20));
    assert(cc_dht11_values_valid(50, 90));
    assert(!cc_dht11_values_valid(51, 60));
    assert(!cc_dht11_values_valid(10, 19));
}

static void test_rmc_valid_and_checksum(void)
{
    char lat[24], lon[24];
    const char *sentence = "$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*6A";
    assert(cc_parse_rmc(sentence, lat, sizeof(lat), lon, sizeof(lon)));
    assert(strcmp(lat, "48.117300") == 0);
    assert(strcmp(lon, "11.516667") == 0);
    assert(!cc_parse_rmc("$GPRMC,123519,A,4807.038,N,01131.000,E,022.4,084.4,230394,003.1,W*00", lat, sizeof(lat), lon, sizeof(lon)));
}

static void test_rmc_south_west_and_no_fix(void)
{
    char lat[24], lon[24];
    assert(cc_parse_rmc("$GNRMC,123519,A,3450.000,S,05830.000,W,0,0,010100,,,A", lat, sizeof(lat), lon, sizeof(lon)));
    assert(strcmp(lat, "-34.833333") == 0);
    assert(strcmp(lon, "-58.500000") == 0);
    assert(!cc_parse_rmc("$GNRMC,123519,V,,,,,0,0,010100,,,N", lat, sizeof(lat), lon, sizeof(lon)));
}

static void test_rmc_invalid_coordinates(void)
{
    char lat[24], lon[24];
    assert(!cc_parse_rmc("$GNRMC,123519,A,4860.000,N,01131.000,E,0,0,010100,,,A", lat, sizeof(lat), lon, sizeof(lon)));
    assert(!cc_parse_rmc("$GNRMC,123519,A,4807.038,N,18131.000,E,0,0,010100,,,A", lat, sizeof(lat), lon, sizeof(lon)));
    assert(!cc_parse_rmc("$GNRMC,123519,A,4807.038,Q,01131.000,E,0,0,010100,,,A", lat, sizeof(lat), lon, sizeof(lon)));
}

static void test_frame_build(void)
{
    char frame[256];
    int n = cc_build_frame(frame, sizeof(frame), "34.341568", "108.939770", 4, 65, 12, "CC_001", "demo-key");
    assert(n > 0);
    assert((size_t)n == strlen(frame));
    assert(strstr(frame, "TEMP=4&HUMI=65&ID=12") != NULL);
    assert(strstr(frame, "number=CC_001&key=demo-key&end=1") != NULL);
    n = cc_build_frame(frame, sizeof(frame), "", "", 4, 65, 13, "CC_001", "demo-key");
    assert(n > 0 && strstr(frame, "latitude=&longitude=") != NULL);
    assert(cc_build_frame(frame, sizeof(frame), "34.3", "", 4, 65, 1, "CC_001", "demo-key") < 0);
    assert(cc_build_frame(frame, sizeof(frame), "91.0", "108.0", 4, 65, 1, "CC_001", "demo-key") < 0);
    assert(cc_build_frame(frame, sizeof(frame), "34.3", "108.0", 51, 65, 1, "CC_001", "demo-key") < 0);
    assert(cc_build_frame(frame, sizeof(frame), "34.3", "108.0", 4, 65, 1, "CC 001", "demo-key") < 0);
    assert(cc_build_frame(frame, 8, "34.3", "108.0", 4, 65, 1, "CC_001", "demo-key") < 0);
}

int main(void)
{
    test_dht_checksum_and_range();
    test_rmc_valid_and_checksum();
    test_rmc_south_west_and_no_fix();
    test_rmc_invalid_coordinates();
    test_frame_build();
    puts("PASS: C host-core tests (DHT11, RMC, coordinate conversion, frame validation)");
    return 0;
}

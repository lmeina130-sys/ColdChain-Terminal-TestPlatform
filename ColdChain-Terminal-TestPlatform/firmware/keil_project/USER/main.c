#include "sys.h"
#include "delay.h"
#include "usart.h"
#include "usart2.h"
#include "usart3.h"
#include "dht11.h"
#include "oled.h"
#include "string.h"
#include "stdio.h"
#include "BC20.h"
#include "cc_protocol.h"

/* Change these values for each device and for the server you control. */
#define DEVICE_NUMBER "CC_001"
#define DEVICE_KEY    "demo-device-key"
#define RMC_BUFFER_SIZE 160
#define FRAME_BUFFER_SIZE 240

static u8 temperature_c;
static u8 humidity_percent;
static uint32_t packet_id = 0;

static int extract_rmc(const char *response, char *out, size_t capacity)
{
    const char *start;
    const char *end;
    size_t length;

    if (response == NULL || out == NULL || capacity == 0) return 0;
    out[0] = '\0';
    start = strstr(response, "$GNRMC");
    if (start == NULL) start = strstr(response, "$GPRMC");
    if (start == NULL) return 0;

    end = strpbrk(start, "\r\n");
    if (end == NULL) end = start + strlen(start);
    length = (size_t)(end - start);
    if (length == 0 || length >= capacity) return 0;
    memcpy(out, start, length);
    out[length] = '\0';
    return 1;
}

static void reset_modem_rx_buffer(void)
{
    buf_uart2.index = 0;
    buf_uart2.overflow = 0;
    memset(buf_uart2.buf, 0, sizeof(buf_uart2.buf));
}

static void display_sensor_values(void)
{
    OLED_ShowSZ(40, 0, temperature_c / 10 + 16);
    OLED_ShowSZ(48, 0, temperature_c % 10 + 16);
    OLED_ShowSZ(104, 0, humidity_percent / 10 + 16);
    OLED_ShowSZ(112, 0, humidity_percent % 10 + 16);
}

int main(void)
{
    char rmc[RMC_BUFFER_SIZE];
    char latitude[24];
    char longitude[24];
    char payload[FRAME_BUFFER_SIZE];
    char length_text[12];
    int payload_length;

    SystemInit();
    delay_init();
    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_2);
    usart_init(115200);
    usart2_init(115200);
    usart3_init(9600);
    I2C_Configuration();
    OLED_Init();
    OLED_Fill(0x00);
    OLED_ShowStr(0, 0, "Temp:   Humi:  %", 2);

    if (strlen(DEVICE_NUMBER) == 0 || strlen(DEVICE_KEY) == 0) {
        printf("Device configuration is empty\r\n");
        while (1) delay_ms(1000);
    }

    /* The original main loop read DHT11 without calling DHT11_Init(). */
    while (DHT11_Init() != 0) {
        OLED_ShowStr(0, 2, "DHT11 init error", 1);
        printf("DHT11 initialization failed; retrying\r\n");
        delay_ms(1000);
    }

    while (BC20_Init() != 0) {
        printf("BC20 initialization failed; retrying\r\n");
        delay_ms(3000);
    }
    while (BC20_INITGNSS() != 0) {
        printf("GNSS initialization failed; retrying\r\n");
        delay_ms(5000);
    }
    while (BC20_PDPACT() != 0) {
        printf("PDP attach failed; retrying\r\n");
        delay_ms(5000);
    }
    while (BC20_ConTCP() != 0) {
        printf("TCP connect failed; retrying\r\n");
        delay_ms(5000);
    }

    while (1) {
        if (DHT11_Read_Data(&temperature_c, &humidity_percent) != 0) {
            printf("DHT11 read/checksum error\r\n");
            delay_ms(2000);
            continue;
        }
        if (!cc_dht11_values_valid(temperature_c, humidity_percent)) {
            printf("DHT11 value out of documented range\r\n");
            delay_ms(2000);
            continue;
        }
        display_sensor_values();

        latitude[0] = '\0';
        longitude[0] = '\0';
        rmc[0] = '\0';

        reset_modem_rx_buffer();
        u2_printf("AT+QGNSSRD=\"NMEA/RMC\"\r\n");
        delay_ms(1500);

        if (!buf_uart2.overflow && extract_rmc(buf_uart2.buf, rmc, sizeof(rmc))) {
            if (!cc_parse_rmc(rmc, latitude, sizeof(latitude), longitude, sizeof(longitude))) {
                latitude[0] = '\0';
                longitude[0] = '\0';
                printf("GNSS RMC invalid/no fix; send sensor data without GPS\r\n");
            }
        } else {
            printf("GNSS RMC unavailable/overflow; send sensor data without GPS\r\n");
        }
        reset_modem_rx_buffer();

        payload_length = cc_build_frame(payload, sizeof(payload),
                                        latitude, longitude,
                                        temperature_c, humidity_percent,
                                        packet_id, DEVICE_NUMBER, DEVICE_KEY);
        if (payload_length < 0) {
            printf("Payload build failed: %d\r\n", payload_length);
            delay_ms(2000);
            continue;
        }
        if (snprintf(length_text, sizeof(length_text), "%d", payload_length) <= 0) {
            printf("Payload length format failed\r\n");
            delay_ms(2000);
            continue;
        }

        /* Pass the address of a decimal string, never cast the integer length to a pointer. */
        if (BC20_Senddata((uint8_t *)length_text, (uint8_t *)payload) == 0) {
            printf("TX accepted by modem: packet=%lu, bytes=%d\r\n",
                   (unsigned long)packet_id, payload_length);
            packet_id++;
        } else {
            printf("BC20 send failed: packet=%lu\r\n", (unsigned long)packet_id);
        }
        delay_ms(2000);
    }
}

#include "BC20.h"
#include "usart2.h"
#include "usart3.h"
#include "string.h"
#include "stdio.h"
#include "stdlib.h"
#include "oled.h"

/* Replace this reserved documentation address with your own reachable TCP server. */
#ifndef SERVERIP
#define SERVERIP "192.0.2.10"
#endif
#ifndef SERVERPORT
#define SERVERPORT 1001
#endif

char *strx;
char *extstrx;
char atstr[BUFLEN];
int err;
int socketnum = 0;
BC20 BC20_Status;

static void modem_rx_reset(void)
{
    buf_uart2.index = 0;
    buf_uart2.overflow = 0;
    memset(buf_uart2.buf, 0, sizeof(buf_uart2.buf));
}

static int wait_for_text(const char *success_a, const char *success_b,
                         const char *failure, unsigned int timeout_ms)
{
    unsigned int elapsed = 0;
    while (elapsed <= timeout_ms) {
        if (buf_uart2.overflow) return -1;
        if (failure != NULL && strstr((const char *)buf_uart2.buf, failure) != NULL) return -1;
        if ((success_a != NULL && strstr((const char *)buf_uart2.buf, success_a) != NULL) ||
            (success_b != NULL && strstr((const char *)buf_uart2.buf, success_b) != NULL)) return 0;
        delay_ms(20);
        elapsed += 20;
    }
    return -1;
}

void Clear_Buffer(void)
{
    buf_uart2.buf[BUFLEN] = '\0';
    if (buf_uart2.buf[0] != '\0') printf("%s", buf_uart2.buf);
    modem_rx_reset();
}

int BC20_Init(void)
{
    int attempt;
    int registered = 0;

    OLED_ShowStr(0, 4, "START NBIOT...", 1);
    for (attempt = 0; attempt < 30; ++attempt) {
        modem_rx_reset();
        u2_printf("AT\r\n");
        if (wait_for_text("OK", NULL, "ERROR", 500) == 0) break;
    }
    if (attempt >= 30) return 1;

    modem_rx_reset();
    u2_printf("AT+CIMI\r\n");
    if (wait_for_text("OK", NULL, "ERROR", 1500) != 0) return 1;
    /* IMSI is intentionally not used as the public device identifier. */
    Clear_Buffer();

    modem_rx_reset();
    u2_printf("AT+CGATT=1\r\n");
    if (wait_for_text("OK", NULL, "ERROR", 3000) != 0) return 1;

    for (attempt = 0; attempt < 60; ++attempt) {
        modem_rx_reset();
        u2_printf("AT+CGATT?\r\n");
        if (wait_for_text("+CGATT: 1", NULL, "ERROR", 1000) == 0) break;
    }
    if (attempt >= 60) return 1;

    modem_rx_reset();
    u2_printf("AT+CSQ\r\n");
    wait_for_text("+CSQ", NULL, "ERROR", 1000);
    Clear_Buffer();

    for (attempt = 0; attempt < 60; ++attempt) {
        modem_rx_reset();
        u2_printf("AT+CEREG?\r\n");
        if (wait_for_text("+CEREG: 0,1", "+CEREG: 1,1", "ERROR", 1000) == 0 ||
            strstr((const char *)buf_uart2.buf, "+CEREG: 0,5") != NULL ||
            strstr((const char *)buf_uart2.buf, "+CEREG: 1,5") != NULL) {
            registered = 1;
            break;
        }
    }
    if (!registered) return 1;
    OLED_ShowStr(0, 4, "NB NETWORK [OK]", 1);
    Clear_Buffer();
    return 0;
}

int BC20_INITGNSS(void)
{
    int attempt;
    modem_rx_reset();
    u2_printf("AT+QGNSSC=1\r\n");
    if (wait_for_text("OK", NULL, "ERROR", 3000) != 0) return -1;

    for (attempt = 0; attempt < 30; ++attempt) {
        modem_rx_reset();
        u2_printf("AT+QGNSSC?\r\n");
        if (wait_for_text("+QGNSSC: 1", NULL, "ERROR", 1500) == 0) break;
    }
    if (attempt >= 30) return -1;

    modem_rx_reset();
    u2_printf("AT+QGNSSAGPS=1\r\n");
    wait_for_text("OK", NULL, "ERROR", 1000);
    modem_rx_reset();
    u2_printf("AT+QGNSSDB=1\r\n");
    wait_for_text("OK", NULL, "ERROR", 1000);
    modem_rx_reset();
    return 0;
}

int BC20_PDPACT(void)
{
    int attempt;
    for (attempt = 0; attempt < 30; ++attempt) {
        modem_rx_reset();
        u2_printf("AT+CGATT?\r\n");
        if (wait_for_text("+CGATT: 1", NULL, "ERROR", 1000) == 0) break;
        modem_rx_reset();
        u2_printf("AT+CGATT=1\r\n");
        if (wait_for_text("OK", NULL, "ERROR", 2000) != 0) return -1;
    }
    if (attempt >= 30) return -1;
    modem_rx_reset();
    u2_printf("AT+QICLOSE=0\r\n");
    wait_for_text("OK", NULL, "ERROR", 1000);
    modem_rx_reset();
    return 0;
}

int BC20_ConTCP(void)
{
    int attempt;
    int n;
    memset(atstr, 0, sizeof(atstr));
    OLED_ShowStr(0, 4, "CONNECT TO [..]", 1);
    n = snprintf(atstr, sizeof(atstr),
                 "AT+QIOPEN=1,%d,\"TCP\",\"%s\",%d,0,1\r\n",
                 socketnum, SERVERIP, SERVERPORT);
    if (n <= 0 || n >= (int)sizeof(atstr)) return -1;

    modem_rx_reset();
    u2_printf("%s", atstr);
    for (attempt = 0; attempt < 100; ++attempt) {
        if (strstr((const char *)buf_uart2.buf, "+QIOPEN: 0,0") != NULL) {
            Clear_Buffer();
            OLED_ShowStr(0, 4, "CONNECT TO [OK]", 1);
            return 0;
        }
        if (strstr((const char *)buf_uart2.buf, "+QIOPEN: 0,") != NULL &&
            strstr((const char *)buf_uart2.buf, "+QIOPEN: 0,0") == NULL) break;
        if (buf_uart2.overflow) break;
        delay_ms(100);
    }
    Clear_Buffer();
    OLED_ShowStr(0, 4, "CONNECT TO [NO]", 1);
    return -1;
}

int BC20_Senddata(uint8_t *len, uint8_t *data)
{
    int attempt;
    int data_length;
    int command_length;
    int send_ok = 0;

    if (len == NULL || data == NULL) return -1;
    data_length = atoi((const char *)len);
    if (data_length <= 0 || data_length != (int)strlen((const char *)data)) return -1;
    if (data_length > 220) return -1;

    /* Retains the inline QISEND form from the supplied firmware; verify against the exact BC20 AT manual. */
    command_length = snprintf(atstr, sizeof(atstr), "AT+QISEND=%d,%s,%s\r\n",
                              socketnum, (const char *)len, (const char *)data);
    if (command_length <= 0 || command_length >= (int)sizeof(atstr)) return -1;

    modem_rx_reset();
    OLED_ShowStr(0, 4, "SEND DATA  [..]", 1);
    u2_printf("%s", atstr);
    for (attempt = 0; attempt < 100; ++attempt) {
        if (buf_uart2.overflow) break;
        if (strstr((const char *)buf_uart2.buf, "ERROR") != NULL ||
            strstr((const char *)buf_uart2.buf, "SEND FAIL") != NULL) break;
        if (strstr((const char *)buf_uart2.buf, "SEND OK") != NULL ||
            strstr((const char *)buf_uart2.buf, "OK") != NULL) {
            send_ok = 1;
            break;
        }
        delay_ms(20);
    }
    Clear_Buffer();
    if (send_ok) {
        OLED_ShowStr(0, 4, "SEND DATA  [OK]", 1);
        return 0;
    }
    OLED_ShowStr(0, 4, "SEND DATA  [NO]", 1);
    return -1;
}

void BC20_RECData(void)
{
    modem_rx_reset();
    u2_printf("AT+QIRD=%d,%d\r\n", socketnum, 100);
    wait_for_text("+QIRD", NULL, "ERROR", 1000);
    Clear_Buffer();
}

#ifndef __USART2_H
#define	__USART2_H

#include "stm32f10x.h"
#include <stdint.h>
#include <stdio.h>

#define USART2_REC_LEN  			200  	//定义最大接收字节数 200
#define USART2_MAX_SEND_LEN		256	  //定义最大发送字节数 200

#define BUFLEN 256      //数组缓存大小

typedef struct _UART_BUF
{
    char buf[BUFLEN + 1];
    volatile unsigned int index;
    volatile uint8_t overflow;
} UART_BUF;
extern UART_BUF buf_uart2;     //NBIOT

extern u16 USART2_RX_STA;         		//接收状态标记
extern u8  USART2_RX_BUF[USART2_REC_LEN]; //接收缓冲,最大USART_REC_LEN个字节.末字节为换行符 
extern u8  USART2_TX_BUF[USART2_MAX_SEND_LEN]; 			//发送缓冲,最大USART3_MAX_SEND_LEN字节
void usart2_init(u32 bound);
void u2_printf(char* fmt,...);

#endif /* __USART1_H */




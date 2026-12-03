#ifndef __BC20_H
#define __BC20_H
#include "usart.h"
#include "usart2.h"
#include <sys.h>	
#include "delay.h"

void Clear_Buffer(void);//清空缓存	
int BC20_Init(void);
int BC20_INITGNSS(void);//启动GPS
int BC20_PDPACT(void);
int BC20_ConTCP(void);
void BC20_RECData(void);
int BC20_Senddata(uint8_t *len,uint8_t *data);
typedef struct
{
   uint8_t CSQ;    
   uint8_t Socketnum;   //编号
   uint8_t reclen[10];   //获取到数据的长度
   uint8_t res;      
   uint8_t recdatalen[10];
   uint8_t recdata[100];
	uint8_t cardIMSI[80];       //卡号存放
} BC20;


#endif



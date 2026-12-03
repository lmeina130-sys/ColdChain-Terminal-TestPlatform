/***************STM32F103C8T6**********************
 * 文件名  ：usart2
 * 硬件连接：------------------------
 *          | PA2  - USART1(Tx)      |
 *          | PA3  - USART1(Rx)      |
 *           ------------------------
********************LIGEN*************************/
#include "usart2.h" 	 
#include "string.h"
#include "stdarg.h"	 	  

//u8 USART2_RX_BUF[USART2_REC_LEN]; 				//接收缓冲,最大USART2_REC_LEN个字节.
u8 USART2_TX_BUF[USART2_MAX_SEND_LEN]; 	  //发送缓冲,最大USART2_MAX_SEND_LEN字节
UART_BUF buf_uart2;     //NBIOT 
u16 USART2_RX_STA=0;   	
char RxCounter2,RxBuffer2[BUFLEN];     //接收缓冲,最大USART_REC_LEN个字节.

void usart2_init(u32 bound)
{
	NVIC_InitTypeDef NVIC_InitStructure;
	GPIO_InitTypeDef GPIO_InitStructure;
	USART_InitTypeDef USART_InitStructure;
 
	RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);	// GPIOA时钟
	RCC_APB1PeriphClockCmd(RCC_APB1Periph_USART2,ENABLE); //串口2时钟使能
 
 	USART_DeInit(USART2);  //复位串口3
		 //USART2_TX   PA2
  GPIO_InitStructure.GPIO_Pin = GPIO_Pin_2; //PB10
  GPIO_InitStructure.GPIO_Speed = GPIO_Speed_50MHz;
  GPIO_InitStructure.GPIO_Mode = GPIO_Mode_AF_PP;	//复用推挽输出
  GPIO_Init(GPIOA, &GPIO_InitStructure); 
   
    //USART2_RX	  PA3
  GPIO_InitStructure.GPIO_Pin = GPIO_Pin_3;
  GPIO_InitStructure.GPIO_Mode = GPIO_Mode_IN_FLOATING;//浮空输入
  GPIO_Init(GPIOA, &GPIO_InitStructure);  
	
	USART_InitStructure.USART_BaudRate = bound;//波特率一般设置为115200;
	USART_InitStructure.USART_WordLength = USART_WordLength_8b;//字长为8位数据格式
	USART_InitStructure.USART_StopBits = USART_StopBits_1;//一个停止位
	USART_InitStructure.USART_Parity = USART_Parity_No;//无奇偶校验位
	USART_InitStructure.USART_HardwareFlowControl = USART_HardwareFlowControl_None;//无硬件数据流控制
	USART_InitStructure.USART_Mode = USART_Mode_Rx | USART_Mode_Tx;	//收发模式
  
	USART_Init(USART2, &USART_InitStructure); //初始化串口	2
  
 
	USART_Cmd(USART2, ENABLE);                    //使能串口 
	
	//使能接收中断
  USART_ITConfig(USART2, USART_IT_RXNE, ENABLE);//开启中断   
	
	//设置中断优先级
	NVIC_InitStructure.NVIC_IRQChannel = USART2_IRQn;
	NVIC_InitStructure.NVIC_IRQChannelPreemptionPriority=3 ;//抢占优先级3
	NVIC_InitStructure.NVIC_IRQChannelSubPriority = 3;		//子优先级3
	NVIC_InitStructure.NVIC_IRQChannelCmd = ENABLE;			//IRQ通道使能
	NVIC_Init(&NVIC_InitStructure);	//根据指定的参数初始化VIC寄存器
	
	USART2_RX_STA=0;		//清零
}

void nbiot_receive_process_event(unsigned char ch)
{
    if (buf_uart2.index >= BUFLEN) {
        buf_uart2.overflow = 1;
        buf_uart2.index = 0;
        memset(buf_uart2.buf, 0, sizeof(buf_uart2.buf));
    }
    buf_uart2.buf[buf_uart2.index++] = (char)ch;
    buf_uart2.buf[buf_uart2.index] = '\0';
}

void USART2_IRQHandler(void)                            //串口2接收函数
{
    if(USART_GetITStatus(USART2, USART_IT_RXNE)==SET)
    {
        nbiot_receive_process_event(USART_ReceiveData(USART2));
        USART_ClearITPendingBit(USART2,USART_IT_RXNE);
    }

    if(USART_GetFlagStatus(USART2,USART_FLAG_ORE)==SET)
    {
        nbiot_receive_process_event(USART_ReceiveData(USART2));
        USART_ClearFlag(USART2,USART_FLAG_ORE);
    }
}
//串口2,printf 函数
//确保一次发送数据不超过USART2_MAX_SEND_LEN字节
void u2_printf(char* fmt,...) //...表示可变参数（多个可变参数组成一个列表，后面有专门的指针指向他），不限定个数和类型 
{  
	u16 i,j; 
	int formatted_length;
	va_list ap;
	va_start(ap,fmt);
	formatted_length = vsnprintf((char*)USART2_TX_BUF, sizeof(USART2_TX_BUF), fmt, ap);
	va_end(ap);
	if (formatted_length < 0 || formatted_length >= (int)sizeof(USART2_TX_BUF)) return;
	i=(u16)formatted_length;
	for(j=0;j<i;j++)							//循环发送数据
	{
	  while(USART_GetFlagStatus(USART2,USART_FLAG_TC)==RESET); //循环发送,直到发送完毕   
		USART_SendData(USART2,USART2_TX_BUF[j]);  //把格式化字符串从开发板串口送出去 
	}
}


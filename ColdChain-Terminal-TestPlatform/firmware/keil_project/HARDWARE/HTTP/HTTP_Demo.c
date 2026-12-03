#include <string.h>
#include <stdio.h>
#include <stdint.h>
#include "string.h"  
#include "delay.h"
/**
  * @brief   组HTTP 协议包
  * @param   pkt   报文缓存指针
  *	@param 	 devid 设备ID，定义在main.c文件中，需要根据自己的设备修改
	* @param   devkey 设备密钥定义在Main.c文件中，需要根据自己的设备修改
	*	@param 	 val1  上传数据值1
  *	@param 	 val2  上传数据值2
  * @retval  返回值:整个包的长度
  */
u8 HTTP_PostPkt(char *pkt,char *udpdataid,char *devid,char *devkey,char *val1, char *val2)
{
	 char dataBuf[100] = {0};
    *pkt = 0;
	 if(strstr((const char*)udpdataid,(const char*)"gpsdata"))
	 {
		sprintf(dataBuf, "/lat/%s/lng/%s", val1, val2);     //采用分割字符串格式:type = 5
	 }
	 else if(strstr((const char*)udpdataid,(const char*)"Uploadtemp"))
	 {
		 sprintf(dataBuf, "/temperature/%s/humidity/%s", val1, val2);     //采用分割字符串格式:type = 5
	 }
		strcat(pkt, "POST /v1/");	
		strcat(pkt, udpdataid);
		strcat(pkt, "/");
		strcat(pkt, devid);
		strcat(pkt, "/");
		strcat(pkt, devkey);
	 
		strcat(pkt, dataBuf);		
    strcat(pkt, " HTTP/1.1\r\n");	
		strcat(pkt, "Host:api.nnhpiot.com\r\n");
		strcat(pkt, "\r\n");
    return strlen(pkt);
}
/**
  * @brief   组HTTP 协议包
  * @param   pkt   报文缓存指针
  *	@param 	 devid 设备ID，定义在main.c文件中，需要根据自己的设备修改
	* @param   devkey 设备密钥定义在Main.c文件中，需要根据自己的设备修改
	*	@param 	 val1  上传数据值1
  *	@param 	 val2  上传数据值2
  * @retval  返回值:整个包的长度
  */
u8 HTTP_PostDataPkt(char *pkt,char *temp, char *humi,char *lat, char *lon)
{
	  *pkt = 0;		
		strcat(pkt, "{\"datastreams\":[{\"id\":\"Temp\",\"datapoints\":[{\"value\":");
	  strcat(pkt, temp);
		strcat(pkt, "}]},{\"id\":\"humi\",\"datapoints\":[{\"value\":");
		strcat(pkt, humi);
	  strcat(pkt, "}]},{\"id\":\"GPS\",\"datapoints\":[{\"value\":{\"lat\":");
	  strcat(pkt, lat);
	  strcat(pkt, ",\"lon\":");
	  strcat(pkt, lon);	
	  strcat(pkt, "}}]}]}");	
		strcat(pkt, "\r\n");
    return strlen(pkt);
}

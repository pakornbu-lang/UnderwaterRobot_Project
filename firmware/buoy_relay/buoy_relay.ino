#include <WiFi.h>

const char* ssid = "ROBOT_BUOY";
const char* password = "Buoy12345";

void setup() {
  Serial.begin(115200);
  WiFi.softAP(ssid, password);
  Serial.print("Buoy AP Ready! IP: ");
  Serial.println(WiFi.softAPIP()); // ปกติจะได้ 192.168.4.1
}

void loop() {
  delay(10000);
}

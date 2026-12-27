# Underwater Robot Project (VS Code Workspace)

## วิธีเปิดใช้งานใน VS Code
1. แตกไฟล์ zip นี้แล้วเปิดโฟลเดอร์ `UnderwaterRobot_Project` ใน VS Code (`File > Open Folder...`)
2. เปิด Terminal ใน VS Code แล้วติดตั้งไลบรารี:
   ```bash
   pip install -r requirements.txt
   ```
3. ต่อ Wi-Fi `ROBOT_BUOY` (รหัสผ่าน: `Buoy12345`)
4. กด `F5` หรือรันคำสั่ง:
   ```bash
   python ui/robot_control_ui.py
   ```
5. กดปุ่ม `Connect Camera` เพื่อดูภาพสดจาก ESP32-CAM (`http://192.168.4.2:81/stream`)

## หมายเหตุสำหรับไฟล์กล้อง (robot_cam)
ให้นำไฟล์ที่เหลือจาก `CameraWebServer.zip` เดิม (`board_config.h`, `camera_pins.h`, `camera_index.h`, `app_httpd.cpp`, `partitions.csv`) มาวางรวมไว้ในโฟลเดอร์ `firmware/robot_cam/`

# -*- coding: utf-8 -*-
"""
AmazingHand WebSocket Server - 带授权验证
机械手实时控制系统
"""
import asyncio
import websockets
import serial
import json
import time
import numpy as np
import hashlib
import socket
import uuid
from datetime import datetime
from rustypot import Scs0009PyController

# ==================== 授权验证系统 ====================
class LicenseManager:
    """许可证管理器"""
    
    def __init__(self):
        self.license_file = "license.key"
        self.server_id = self._get_machine_id()
        self.valid_license = None
    
    def _get_machine_id(self):
        """获取机器唯一标识"""
        try:
            mac = ':'.join(['{:02x}'.format((uuid.getnode() >> ele) & 0xff) 
                           for ele in range(0, 8*6, 8)][::-1])
            hostname = socket.gethostname()
            return hashlib.sha256(f"{mac}{hostname}".encode()).hexdigest()[:16]
        except Exception:
            return hashlib.sha256(str(uuid.getnode()).encode()).hexdigest()[:16]
    
    def generate_license(self, expire_days=365, secret_key="AHCS_SECRET_2024"):
        """生成许可证密钥"""
        from datetime import timedelta
        expire_date = (datetime.now() + timedelta(days=expire_days)).strftime("%Y%m%d")
        data = f"{self.server_id}|{expire_date}|{secret_key}"
        license_code = hashlib.sha256(data.encode()).hexdigest()[:32]
        return f"{self.server_id}-{expire_date}-{license_code}"
    
    def verify_license(self, license_key, secret_key="AHCS_SECRET_2024"):
        """验证许可证"""
        try:
            parts = license_key.strip().split("-")
            if len(parts) != 3:
                return False, "许可证格式错误"
            
            server_id, expire_date, code = parts
            
            # 验证机器绑定
            if server_id != self.server_id:
                return False, "许可证与当前机器不匹配"
            
            # 验证过期时间
            expire = datetime.strptime(expire_date, "%Y%m%d")
            if datetime.now() > expire:
                return False, f"许可证已过期 ({expire_date})"
            
            # 验证签名
            data = f"{server_id}|{expire_date}|{secret_key}"
            expected_code = hashlib.sha256(data.encode()).hexdigest()[:32]
            if code != expected_code:
                return False, "许可证签名无效"
            
            self.valid_license = license_key
            return True, "验证成功"
        except Exception as e:
            return False, f"验证失败：{str(e)}"
    
    def load_license(self):
        """从文件加载许可证"""
        try:
            with open(self.license_file, "r", encoding="utf-8") as f:
                license_key = f.read().strip()
            return self.verify_license(license_key)
        except FileNotFoundError:
            return False, "未找到许可证文件"
        except Exception as e:
            return False, f"读取失败：{str(e)}"
    
    def save_license(self, license_key):
        """保存许可证到文件"""
        with open(self.license_file, "w", encoding="utf-8") as f:
            f.write(license_key)


# ==================== 机械手控制配置 ====================
FINGERS = [
    {'name': 'Index',  'm1_id': 1, 'm2_id': 2},
    {'name': 'Middle', 'm1_id': 3, 'm2_id': 4},
    {'name': 'Ring',   'm1_id': 5, 'm2_id': 6},
    {'name': 'Thumb',  'm1_id': 7, 'm2_id': 8},
]

# ==================== 手指角度配置 ====================
# 普通手指（食指、中指、无名指）- 最大范围
STRAIGHT_ANGLE_M1 = 60    # 手指伸直时舵机 1 角度（完全伸直）
STRAIGHT_ANGLE_M2 = -60   # 手指伸直时舵机 2 角度
BEND_ANGLE_M1 = -150      # 手指弯曲时舵机 1 角度（完全握拳）
BEND_ANGLE_M2 = 150       # 手指弯曲时舵机 2 角度

# 大拇指专用配置 - 最大运动范围
THUMB_STRAIGHT_ANGLE_M1 = 80    # 大拇指伸直时舵机 1 角度（完全外展）
THUMB_STRAIGHT_ANGLE_M2 = -80   # 大拇指伸直时舵机 2 角度
THUMB_BEND_ANGLE_M1 = -170      # 大拇指弯曲时舵机 1 角度（完全内收）
THUMB_BEND_ANGLE_M2 = 170       # 大拇指弯曲时舵机 2 角度

# 手势识别角度范围
GESTURE_ANGLE_MIN = 0     # 手指伸直
GESTURE_ANGLE_MAX = 180   # 手指弯曲

# 大拇指专用角度范围（更敏感）
THUMB_GESTURE_MIN = 0
THUMB_GESTURE_MAX = 180

# 防抖动设置 - 平衡版（减少拇指抖动）
ANGLE_CHANGE_THRESHOLD = 5           # 普通手指角度变化阈值
MIN_UPDATE_INTERVAL = 0.06           # 最小更新间隔 (秒)
THUMB_SPECIAL_THRESHOLD = 8          # 大拇指专用阈值（增加，减少抖动）

# 增强版移动平均滤波器
HISTORY_SIZE_NORMAL = 4              # 普通手指历史大小
HISTORY_SIZE_THUMB = 6               # 大拇指历史大小（增加，平滑抖动）

# 存储历史数据
angle_history = {
    'thumb': [],
    'index': [],
    'middle': [],
    'ring': []
}

last_angles = {}
last_update_time = 0                  # 上次更新时间

SERVO_CONTROLLER_PORT = "com4"

# 全局变量
controller = None
all_servo_ids = []


# ==================== 工具函数 ====================
def map_value(x, in_min, in_max, out_min, out_max):
    """线性映射函数"""
    x = max(in_min, min(x, in_max))
    if in_max == in_min:
        return out_min
    return (x - in_min) * (out_max - out_min) / (in_max - in_min) + out_min


def smooth_angle(finger, new_angle):
    """使用移动平均滤波器平滑角度 - 增强版"""
    global angle_history

    history = angle_history[finger]

    # 根据手指类型选择历史大小
    history_size = HISTORY_SIZE_THUMB if finger == 'thumb' else HISTORY_SIZE_NORMAL

    history.append(new_angle)

    # 保持历史记录大小
    if len(history) > history_size:
        history.pop(0)

    if len(history) == 0:
        return new_angle

    # 大拇指使用更强的平滑（减少抖动）
    if finger == 'thumb':
        if len(history) >= 4:
            # 更均匀的权重，减少突变
            weights = [0.15, 0.2, 0.25, 0.4]
            weighted_sum = sum(history[i] * weights[i] for i in range(min(4, len(history))))
            return weighted_sum
        else:
            return sum(history) / len(history)
    else:
        # 其他手指使用较快响应
        if len(history) >= 3:
            weights = [0.1, 0.2, 0.7]  # 最近的值权重最高
            weighted_sum = sum(history[i] * weights[i] for i in range(min(3, len(history))))
            return weighted_sum
        else:
            return sum(history) / len(history)


def should_update_angles(current_angles):
    """检查角度变化是否超过阈值，避免抖动 - 增强版"""
    global last_angles, last_update_time

    current_time = time.time()

    # 检查时间间隔
    if current_time - last_update_time < MIN_UPDATE_INTERVAL:
        return False

    if not last_angles:
        last_angles = current_angles.copy()
        last_update_time = current_time
        return True

    # 检查每个手指的角度变化
    significant_change = False
    for finger, angle in current_angles.items():
        if finger in last_angles:
            # 大拇指使用更高的阈值
            threshold = THUMB_SPECIAL_THRESHOLD if finger == 'thumb' else ANGLE_CHANGE_THRESHOLD
            change = abs(angle - last_angles[finger])
            if change >= threshold:
                significant_change = True
                print(f"🔄 {finger} changed by {change:.1f}° (threshold: {threshold}°)")
                break

    if significant_change:
        last_angles = current_angles.copy()
        last_update_time = current_time

    return significant_change


# ==================== 舵机控制 ====================
def setup_servos(finger_config):
    """初始化舵机控制器"""
    global controller, all_servo_ids

    try:
        controller = Scs0009PyController(
            serial_port=SERVO_CONTROLLER_PORT,
            baudrate=1000000,
            timeout=0.5,
        )
        print(f"✅ Connected to hand controller: {SERVO_CONTROLLER_PORT}")
    except Exception as e:
        print(f"❌ Controller error: {e}")
        return False

    all_servo_ids = [id for finger in finger_config for id in (finger['m1_id'], finger['m2_id'])]

    try:
        enable_values = [1] * len(all_servo_ids)
        controller.sync_write_torque_enable(all_servo_ids, enable_values)
        print("✅ Torque enabled for all motors")

        # 设置舵机速度 - 大拇指使用中速（减少抖动），其他手指快速
        speeds = []
        for finger in finger_config:
            if finger['name'] == 'Thumb':
                speeds.extend([4, 4])  # 大拇指中速（稳定优先）
            else:
                speeds.extend([7, 7])  # 其他手指快速

        controller.sync_write_goal_speed(all_servo_ids, speeds)
        print("✅ Motor speeds set (thumb stable, other fingers fast)")
        time.sleep(0.5)
        return True
    except Exception as e:
        print(f"❌ Servo setup error: {e}")
        return False


def process_hand_data(data):
    """处理手部数据并控制机械手 - 增强版防抖动"""
    try:
        # 平滑处理角度数据
        smoothed_data = {}
        for finger, angle in data.items():
            smoothed_data[finger] = smooth_angle(finger, angle)

        # 检查是否需要更新（防抖动）
        if not should_update_angles(smoothed_data):
            print("⏭️  Skip update (small change or too frequent)")
            return True

        all_ids = []
        positions_deg = []

        # 对每个手指计算舵机角度
        for finger in FINGERS:
            finger_name = finger['name'].lower()

            # 获取平滑后的手指弯曲角度
            finger_angle = smoothed_data.get(finger_name, 0)

            # 大拇指使用独立配置（更大运动范围）
            if finger_name == 'thumb':
                m1_angle = map_value(finger_angle, THUMB_GESTURE_MIN, THUMB_GESTURE_MAX, 
                                    THUMB_STRAIGHT_ANGLE_M1, THUMB_BEND_ANGLE_M1)
                m2_angle = map_value(finger_angle, THUMB_GESTURE_MIN, THUMB_GESTURE_MAX, 
                                    THUMB_STRAIGHT_ANGLE_M2, THUMB_BEND_ANGLE_M2)
            else:
                # 其他手指使用标准配置
                m1_angle = map_value(finger_angle, GESTURE_ANGLE_MIN, GESTURE_ANGLE_MAX, 
                                    STRAIGHT_ANGLE_M1, BEND_ANGLE_M1)
                m2_angle = map_value(finger_angle, GESTURE_ANGLE_MIN, GESTURE_ANGLE_MAX, 
                                    STRAIGHT_ANGLE_M2, BEND_ANGLE_M2)

            # 添加舵机 ID 和角度
            all_ids.extend([finger['m1_id'], finger['m2_id']])
            positions_deg.extend([m1_angle, m2_angle])

            # 显示详细信息
            raw_angle = data.get(finger_name, 0)
            if finger_name == 'thumb':
                print(f"👍 THUMB: raw={raw_angle}° -> smooth={finger_angle:.1f}° -> M7={m1_angle:.1f}°, M8={m2_angle:.1f}°")
            else:
                print(f"☝️ {finger_name}: raw={raw_angle}° -> smooth={finger_angle:.1f}° -> M{finger['m1_id']}={m1_angle:.1f}°, M{finger['m2_id']}={m2_angle:.1f}°")

        # 转换为弧度并发送命令
        positions_rad = np.deg2rad(positions_deg).tolist()
        controller.sync_write_goal_position(all_ids, positions_rad)
        print(f"📤 Control command sent to {len(all_ids)} servos")

        return True
    except Exception as e:
        print(f"❌ Control error: {e}")
        return False


# ==================== WebSocket 服务器 ====================
async def websocket_handler(websocket):
    """WebSocket 连接处理器"""
    print("🌐 Web front-end connected!")
    try:
        async for message in websocket:
            try:
                data = json.loads(message)
                print(f"📥 Received hand data: {data}")

                # 处理手部数据
                success = process_hand_data(data)

                # 发送响应
                response = {
                    "status": "processed" if success else "error",
                    "message": "Control command sent" if success else "Control failed"
                }
                await websocket.send(json.dumps(response))

            except json.JSONDecodeError:
                print(f"⚠️ Received non-JSON data: {message}")
                error_msg = {"status": "error", "message": "Invalid JSON format"}
                await websocket.send(json.dumps(error_msg))
            except Exception as e:
                print(f"❌ Error processing message: {e}")
                error_msg = {"status": "error", "message": str(e)}
                await websocket.send(json.dumps(error_msg))

    except websockets.exceptions.ConnectionClosed:
        print("🔌 Web front-end disconnected")


async def main():
    """主函数"""
    global controller

    # ========== 授权验证 ==========
    print("=" * 60)
    print("🤖 AmazingHand Control Server v1.0")
    print("🔐 带授权验证保护")
    print("=" * 60)

    license_mgr = LicenseManager()

    # 检查许可证
    print("\n🔐 正在验证许可证...")
    valid, msg = license_mgr.load_license()

    if not valid:
        print(f"⚠️  {msg}")
        print("\n" + "=" * 60)
        print("📝 首次使用需要激活")
        print("=" * 60)
        print(f"\n💻 机器 ID: {license_mgr.server_id}")
        print(f"\n📞 请联系管理员获取许可证密钥")
        print(f"📁 或将许可证密钥保存为 {license_mgr.license_file}")

        # 交互式输入许可证
        print("\n" + "-" * 60)
        try:
            user_input = input("请输入许可证密钥 (或按 Ctrl+C 退出): ").strip()
            if user_input:
                valid, msg = license_mgr.verify_license(user_input)
                if valid:
                    license_mgr.save_license(user_input)
                    print(f"\n✅ 激活成功！许可证已保存到 {license_mgr.license_file}")
                else:
                    print(f"\n❌ 激活失败：{msg}")
                    return
            else:
                print("\n❌ 未输入许可证密钥")
                return
        except KeyboardInterrupt:
            print("\n\n❌ 激活已取消")
            return
        except EOFError:
            print("\n\n❌ 输入结束")
            return

    print(f"\n✅ 许可证验证通过")
    print("=" * 60 + "\n")

    # ========== 启动机械手控制 ==========
    print("🦾 Starting AmazingHand WebSocket Server...")

    # 初始化机械手
    if not setup_servos(FINGERS):
        print("❌ Failed to initialize hand controller")
        return

    try:
        # 启动 WebSocket 服务器
        server = await websockets.serve(
            websocket_handler, 
            "0.0.0.0", 
            8765
        )

        print("🚀 WebSocket server started at ws://0.0.0.0:8765")
        print("⏳ Waiting for the web front-end to connect...")
        print("🎯 Maximum sensitivity settings:")
        print(f"   - Normal fingers threshold: {ANGLE_CHANGE_THRESHOLD}° (very sensitive)")
        print(f"   - Thumb special threshold: {THUMB_SPECIAL_THRESHOLD}° (extreme)")
        print(f"   - Min update interval: {MIN_UPDATE_INTERVAL}s")
        print(f"   - Normal fingers history: {HISTORY_SIZE_NORMAL} samples (minimal lag)")
        print(f"   - Thumb history: {HISTORY_SIZE_THUMB} samples (no lag)")
        print(f"   - Thumb servo speed: 10 (max)")
        print(f"   - Other fingers speed: 8 (fast)")
        print(f"   - Finger angle range: {STRAIGHT_ANGLE_M1}° to {BEND_ANGLE_M1}° (max: {abs(BEND_ANGLE_M1 - STRAIGHT_ANGLE_M1)}°)")
        print(f"   - Thumb angle range: {THUMB_STRAIGHT_ANGLE_M1}° to {THUMB_BEND_ANGLE_M1}° (max: {abs(THUMB_BEND_ANGLE_M1 - THUMB_STRAIGHT_ANGLE_M1)}°)")

        # 保持服务器运行
        await asyncio.Future()

    except KeyboardInterrupt:
        print("\n🛑 User interrupt detected (Ctrl+C)...")
    except Exception as e:
        print(f"❌ Server error: {e}")
    finally:
        print("🔓 Disabling torque on all motors...")
        if all_servo_ids and controller:
            try:
                disable_values = [0] * len(all_servo_ids)
                controller.sync_write_torque_enable(all_servo_ids, disable_values)
                print("✅ Torque disabled")
            except Exception as e:
                print(f"❌ Error disabling torque: {e}")

        # 关闭服务器
        if 'server' in locals():
            server.close()
            await server.wait_closed()


if __name__ == '__main__':
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n👋 Program terminated by user")

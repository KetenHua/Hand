# AmazingHand WebSocket Server

**Real-time Robotic Hand Control System with License Protection**

A high-performance WebSocket backend for precise real-time control of a 4-finger robotic hand (SCS0009 servo-based). Built for low-latency gesture-to-motion translation with advanced anti-jitter algorithms.

### Key Features

- **Enterprise-grade License Management**: Hardware-bound licensing system with machine fingerprinting, expiration validation, and secure signature verification
- **Advanced Motion Smoothing**: Multi-stage moving average filter with per-finger tuning (stronger smoothing on thumb to eliminate jitter)
- **Real-time WebSocket Interface**: High-frequency command processing at `ws://0.0.0.0:8765`
- **Industrial Servo Control**: Full torque management and synchronized position control via `rustypot` SCS0009 controller
- **Production-ready**: Comprehensive error handling, graceful shutdown, detailed logging, and performance monitoring

### Technical Highlights

- Dual-servo per finger architecture with custom angle mapping
- Adaptive thresholding and weighted filtering for stable control
- Hardware-bound licensing tied to MAC + hostname
- Zero-dependency WebSocket protocol with JSON messaging

**Perfect for** robotics research, human-machine interaction, and precision teleoperation projects.

---

*Built with Python, asyncio, websockets, and industrial-grade servo control.*

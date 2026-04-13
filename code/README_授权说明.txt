Manipulator Control Server - User Manual

File Description
backend.py - Main server program (includes authorization verification system)
license_gen.py - License generation tool (for administrator use only)
license.key - License file (automatically generated after successful activation)
========================================================================================================================================
Quick Start

Client Usage Procedure
First-time program run:

python backend.py

The program will display the current Machine ID. Please send this ID to the administrator to obtain a license.
After receiving the license key, activation can be performed in either of the following two ways:
Paste the license key directly when running the program
Save the license key as a license.key file (in the same directory as backend.py)
Once activated successfully, the WebSocket server will start automatically.
=========================================================================================================================================
Administrator License Generation Procedure
Run the license generator:

python license_gen.py

Select Generate New License and enter the Machine ID provided by the client.
You may specify an expiration period (default: 365 days). After generation, send the key to the client.
Command-line Quick Generation

# Generate a license valid for 365 days by default
python license_gen.py <MachineID>

# Generate a license valid for a specified number of days
python license_gen.py <MachineID> 180
==========================================================================================================================================
Advanced Configuration
Modify the Secret Key
In backend.py and license_gen.py, modify the following constant and ensure consistency between the two files:

SECRET_KEY = "Your custom secret key"

Modify the Default Validity Period
Edit license_gen.py:

DEFAULT_EXPIRE_DAYS = 365

Modify the Service Port
In backend.py, change the WebSocket server port (default: 8765).

License Format
The license format is:
MachineID-ExpirationDate-Signature

Example
a1b2c3d4e5f6g7h8-20270321-0123456789abcdef0123456789abcdef
-Machine ID: 16 characters, bound to specific hardware
-Expiration Date: 8 digits (YYYYMMDD)
-Signature: 32-character hash value
=======================================================================================================================================
Security Notes
license_gen.py is for administrator use only.
Licenses are strongly bound to Machine IDs and cannot be used on other computers.
It is recommended to replace the SECRET_KEY regularly to improve security.
=======================================================================================================================================
Q: What should the client do after changing computers?
A: The new device will generate a new Machine ID, and a new license must be applied for.
Q: What if the license expires?
A: Contact the administrator to generate a new license.
Q: What if the port is occupied?
A: Modify the port number in backend.py or free the occupied port.

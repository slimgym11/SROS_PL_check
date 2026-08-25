import socks
import re
import platform
import socket
import os
import ipaddress


from credentials_helper import load_credentials # type: ignore
from netmiko import ConnectHandler




###Creds for SSH###

cwd = os.path.dirname(__file__)

# Load decrypted credentials
os.environ['CREDENTIALS'] = load_credentials('servicecred')

# Use the credentials
os.environ['USERNAME'], os.environ['PASSWORD'] = os.environ['CREDENTIALS'].split(':')

# SOCKS proxy setup (if needed)
if platform.system() == "Windows":
    print("Setting up SOCKS proxy...")
    socks.set_default_proxy(socks.SOCKS5, "127.0.0.1", 1095)
    socket.socket = socks.socksocket
else:
    print("Not running on a Windows host. Skipping SOCKS proxy setup...")


coi_routers = ['XXX.XXX.XXX.XXX', 'XXX.XXX.XXX.XXX']




coi_data_set = set()
compare_set = set()

for ip in coi_routers:
    
    device = {
    "device_type": "nokia_sros",
    "host": ip,
    "username": os.environ["USERNAME"],
    "password": os.environ["PASSWORD"],
    "timeout": 16,
    "auth_timeout": 24,
    "banner_timeout": 80,
    "global_delay_factor": 12
}
    print(f"Connecting to {ip}...")
    try:
        net_connect = ConnectHandler(**device)
        prompt = net_connect.find_prompt()
        hostname = prompt.rstrip('#').split(':')[1]

        net_connect.send_command('environment no more')

        #Get prefixes from PL to refrence what the total pool is for the market
        coi_data_raw = net_connect.send_command('show router policy prefix-list "PL-NAME"')
        coi_data_pl = re.findall(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\/\d{1,2}', coi_data_raw)
        coi_data_set.update(coi_data_pl)

        #Get connected IPV4 prefixes
        connected_raw = net_connect.send_command('show router interface | match expression "([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}"')
        connected_prefixes = re.findall(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\/\d{1,2}', connected_raw)
        compare_set.update(connected_prefixes)
        
        #Get static route IPV4 prefixes
        static_raw = net_connect.send_command('show router static-route | match expression "([0-9]{1,3}\.){3}[0-9]{1,3}/[0-9]{1,2}"')
        static_prefixes = re.findall(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\/\d{1,2}', static_raw)
        compare_set.update(static_prefixes)


        net_connect.disconnect()
        print(f"Disconnected from {ip}")

    except Exception as e:
        print(f"Connection failed: {e}")


compare_set.discard("0.0.0.0/0")
total_pool = [ipaddress.ip_network(p) for p in coi_data_set]
used_pool = [ipaddress.ip_network(p, strict=False) for p in compare_set]

unused_space = list(total_pool)

for used in used_pool:
    new_unused_space = []
    for unused in unused_space:
        #Check overlap before running subnet_of to prevent unrelated network errors
        if used.overlaps(unused): 
            if used.subnet_of(unused):
                new_unused_space.extend(list(unused.address_exclude(used)))
            else:
                # If they overlap but 'used' isn't a strict subnet, keep the original 
                # (or handle partial overlaps depending on your data integrity)
                new_unused_space.append(unused)
        else:
            new_unused_space.append(unused)
            
    unused_space = new_unused_space

# Print your final results
for prefix in unused_space:
    print(prefix)
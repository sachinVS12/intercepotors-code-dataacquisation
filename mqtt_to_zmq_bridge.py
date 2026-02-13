import zmq
import paho.mqtt.client as mqtt

# ---------------- CONFIG ----------------
MQTT_BROKER = "192.168.1.231"
MQTT_TOPIC = "sarayu/d1/topic1"

ZMQ_ADDRESS = "tcp://127.0.0.1:5555"
TOTAL_LEN = 49252  # uint16 count

# ---------------- ZMQ ----------------
context = zmq.Context()
zmq_pub = context.socket(zmq.PUB)
zmq_pub.bind(ZMQ_ADDRESS)
print("ZMQ Publisher bound to", ZMQ_ADDRESS)

# ---------------- MQTT ----------------
def on_connect(client, userdata, flags, rc):
    print("MQTT Connected")
    client.subscribe(MQTT_TOPIC)

def on_message(client, userdata, msg):
    if len(msg.payload) != TOTAL_LEN * 2:
        print("Invalid payload size:", len(msg.payload))
        return

    # 🚀 Forward RAW binary directly (fastest)
    zmq_pub.send(msg.payload)
    print("Forwarded frame to ZMQ")

client = mqtt.Client()
client.on_connect = on_connect
client.on_message = on_message

client.connect(MQTT_BROKER)
client.loop_forever()

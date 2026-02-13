///  zmq
const mqtt = require("mqtt");
const zmq = require("zeromq");

// ---------------- MQTT CONFIG ----------------
const mqttBroker = "mqtt://192.168.1.231";
const mqttTopic = "sarayu/d1/topic1";

// ---------------- ZMQ CONFIG ----------------
const zmqAddress = "tcp://127.0.0.1:5555"; // change if needed

// ---------------- PARAMETERS ----------------
const HEADER_LEN = 100;
const samples = 4096;
const num6ch = 6;
const num4ch = 4;
const TOTAL_LEN = 49252;

// ---------------- ZMQ PUB ----------------
const zmqPub = new zmq.Publisher();

async function startZMQ() {
  await zmqPub.bind(zmqAddress);
  console.log("ZMQ Publisher bound to", zmqAddress);
}

// ---------------- MQTT ----------------
const mqttClient = mqtt.connect(mqttBroker);

mqttClient.on("connect", () => {
  console.log("MQTT Connected");
  mqttClient.subscribe(mqttTopic, { qos: 1 });
});

mqttClient.on("message", async (topic, message) => {
  try {
    if (message.length !== TOTAL_LEN * 2) {
      console.error("Invalid MQTT payload size:", message.length);
      return;
    }

    // -------- Convert Buffer → UInt16 --------
    let data = new Array(TOTAL_LEN);
    for (let i = 0; i < TOTAL_LEN; i++) {
      data[i] = message.readUInt16LE(i * 2);
    }

    let index = 0;

    // -------- Parse Sections --------
    const header = data.slice(index, index + HEADER_LEN);
    index += HEADER_LEN;

    const data6ch = data.slice(index, index + samples * num6ch);
    index += samples * num6ch;

    const data4ch = data.slice(index, index + samples * num4ch);
    index += samples * num4ch;

    const tachoFreq = data.slice(index, index + samples);
    index += samples;

    const tachoTrigger = data.slice(index, index + samples);

    // -------- Build JSON --------
    const packet = {
      header: {
        frameA: header[0],
        frameB: header[1],
        totalChannels: header[2],
        sampleRate: header[3],
        samples: header[5],
        tachoChannels: header[6],
      },
      data6ch,
      data4ch,
      tachoFreq,
      tachoTrigger,
      timestamp: Date.now(),
    };

    // -------- Send via ZMQ --------
    await zmqPub.send(JSON.stringify(packet));

    console.log(`Forwarded Frame (${header[0]},${header[1]}) to ZMQ`);
  } catch (err) {
    console.error("Bridge error:", err);
  }
});

// Start ZMQ
startZMQ();

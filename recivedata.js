const mqtt = require("mqtt");

// ---------------- CONFIG ----------------
const broker = "mqtt://192.168.1.231";
const topic = "sarayu/d1/topic1";

// ---------------- PARAMETERS ----------------
const HEADER_LEN = 100;
const samples = 4096;
const num6ch = 6;
const num4ch = 4;
const numTachoChannels = 2;

const TOTAL_LEN = 49252;

// ---------------- MQTT ----------------
const client = mqtt.connect(broker);

client.on("connect", () => {
  console.log("MQTT Subscriber Connected");
  client.subscribe(topic, { qos: 1 });
});

client.on("message", (topic, message) => {
  try {
    if (message.length !== TOTAL_LEN * 2) {
      console.error("Invalid payload size:", message.length);
      return;
    }

    // Convert Buffer → UInt16 array
    let data = new Array(TOTAL_LEN);
    for (let i = 0; i < TOTAL_LEN; i++) {
      data[i] = message.readUInt16LE(i * 2);
    }

    // ---------------- PARSE ----------------
    let index = 0;

    // HEADER
    const header = data.slice(index, index + HEADER_LEN);
    index += HEADER_LEN;

    // 6CH
    const data6ch = data.slice(index, index + samples * num6ch);
    index += samples * num6ch;

    // 4CH
    const data4ch = data.slice(index, index + samples * num4ch);
    index += samples * num4ch;

    // TACHO FREQ
    const tachoFreq = data.slice(index, index + samples);
    index += samples;

    // TACHO TRIGGER
    const tachoTrigger = data.slice(index, index + samples);

    // ---------------- FORMAT JSON ----------------
    const jsonOutput = {
      header: {
        frameA: header[0],
        frameB: header[1],
        totalChannels: header[2],
        sampleRate: header[3],
        samplesPerChannel: header[5],
        tachoChannels: header[6],
      },
      firstSample: {
        ch6: data6ch.slice(0, num6ch),
        ch4: data4ch.slice(0, num4ch),
        tachoFreq: tachoFreq[0],
        tachoTrigger: tachoTrigger[0],
      },
      stats: {
        totalValues: data.length,
        sixChannelLength: data6ch.length,
        fourChannelLength: data4ch.length,
      },
    };

    console.log(JSON.stringify(jsonOutput, null, 2));
  } catch (err) {
    console.error("Receive error:", err);
  }
});

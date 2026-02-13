const zmq = require("zeromq");

const sock = new zmq.Subscriber();
sock.connect("tcp://127.0.0.1:5555");
sock.subscribe("");

console.log("ZMQ Subscriber Connected");

(async () => {
  for await (const [msg] of sock) {
    const data = JSON.parse(msg.toString());
    console.log("Received frame:", data.header);
  }
})();

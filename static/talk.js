const $ = (id) => document.getElementById(id);
let pc = null, mic = null;

async function start() {
  mic = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true },
  });
  pc = new RTCPeerConnection({ iceServers: [] });        // localhost: no STUN needed
  mic.getTracks().forEach((t) => pc.addTrack(t, mic));
  pc.ontrack = (e) => { $("out").srcObject = e.streams[0]; };
  await pc.setLocalDescription(await pc.createOffer());
  await new Promise((done) => {                          // wait for all connection options
    if (pc.iceGatheringState === "complete") return done();
    pc.onicegatheringstatechange = () => pc.iceGatheringState === "complete" && done();
  });
  const r = await fetch("/api/offer", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-API-Key": $("key").value },
    body: JSON.stringify({ sdp: pc.localDescription.sdp, type: pc.localDescription.type }),
  });
  if (!r.ok) throw new Error("server said " + r.status);
  await pc.setRemoteDescription(await r.json());
  $("go").textContent = "Stop";
  $("log").textContent = "Listening...";
}

function stop() {
  if (pc) pc.close();
  if (mic) mic.getTracks().forEach((t) => t.stop());
  pc = mic = null;
  $("go").textContent = "Start talking";
}

$("go").onclick = async () => {
  if (pc) return stop();
  try { await start(); } catch (e) { stop(); $("log").textContent = "Could not start: " + e.message; }
};
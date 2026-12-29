const el = id => document.getElementById(id)
const say = text => { el("message").textContent = text }
el("key").value = localStorage.getItem("flarexSender") || ""
el("remember").checked = !!el("key").value
function remember() {
  if (el("remember").checked) localStorage.setItem("flarexSender", el("key").value.trim())
  else localStorage.removeItem("flarexSender")
}
el("remember").onchange = remember
el("key").onchange = remember
let fix, timer, pending, ticket = JSON.parse(localStorage.getItem("flarexTicket") || "null")
const labels = {
  pending: ["Received by server", "Awaiting operator review. No dispatch confirmed."],
  verified: ["Verified by operator", "No dispatch confirmed yet."],
  dispatched: ["Dispatch recorded", "An operator marked a team as dispatched."],
  resolved: ["Resolved", "An operator closed this incident."],
  dismissed: ["Dismissed", "The operator dismissed this report. No dispatch recorded."]
}

el("gps").onclick = () => {
  fix = null
  const position = el("position")
  position.textContent = "Getting location…"
  const fail = () => { position.textContent = "GPS unavailable. Enter an address." }
  if (!navigator.geolocation) return fail()
  navigator.geolocation.getCurrentPosition(({coords, timestamp}) => {
    const {latitude:lat, longitude:lon, accuracy} = coords
    fix = {lat, lon, accuracy, timestamp}
    position.textContent = lat.toFixed(5) + ", " + lon.toFixed(5) + " · ±" + Math.ceil(accuracy) + " m"
  }, fail, {enableHighAccuracy:true, timeout:9000, maximumAge:0})
}

function track() {
  el("form").hidden = true
  el("tracking").hidden = false
  el("ref").textContent = "REPORT / " + ticket.id.slice(0,8).toUpperCase()
  el("state").textContent = "Checking receipt…"
  el("detail").textContent = "Delivery unconfirmed"
}

async function update(send = false) {
  clearTimeout(timer)
  const current = ticket
  el("retry").hidden = true
  el("fresh").disabled = true
  if (send) say("Sending…")
  try {
    const response = await fetch("/api/sos" + (send ? "" : "/" + current.id), {
      method:send ? "POST" : "GET",
      headers:{"Content-Type":"application/json", Authorization:"Bearer " + (send ? el("key").value.trim() : current.receipt)},
      body:send ? JSON.stringify(pending) : undefined,
      signal:AbortSignal.timeout(10000), cache:"no-store"
    })
    if (send && [401,422].includes(response.status)) {
      reset()
      return say(response.status === 401 ? "Access denied. Check your sender key." : "Check your report details.")
    }
    if (!response.ok) throw Error()
    const data = await response.json()
    const [title, detail] = labels[data.status]
    el("state").textContent = title
    el("detail").textContent = detail + " Updated " + new Date(data.updated_at).toLocaleTimeString()
    say("")
    pending = null
    el("key").value = ""
    if (["resolved","dismissed"].includes(data.status)) return
  } catch {
    say(pending ? "Delivery unconfirmed. Retry or call for help." : "No live updates. Last status may be outdated.")
    el("retry").hidden = !pending
  } finally {
    el("fresh").disabled = false
  }
  timer = setTimeout(() => update(), 4000)
}

function reset() {
  clearTimeout(timer)
  localStorage.removeItem("flarexTicket")
  ticket = pending = null
  el("form").hidden = false
  el("tracking").hidden = true
  say("")
}

el("fresh").onclick = () => {
  if (confirm("Stop tracking this report? This does not cancel an SOS.")) {
    reset()
    location.reload()
  }
}
el("retry").onclick = () => update(true)
el("send").onclick = () => {
  if (ticket) return
  const landmark = el("place").value.trim()
  if (fix && Date.now() - fix.timestamp > 120000) return say("GPS expired. Tap Locate me again.")
  if (!fix && landmark.length < 3) return say("Tap Locate me or enter an address.")
  if (!el("key").value.trim()) return say("Enter your sender access key.")
  if (!window.isSecureContext) return say("Open the secure HTTPS link to send.")
  ticket = {id:crypto.randomUUID(),receipt:Array.from(crypto.getRandomValues(new Uint8Array(32)), b=>b.toString(16).padStart(2,"0")).join("")}
  pending = {...ticket, landmark, contact:el("contact").value.trim()}
  if (fix) Object.assign(pending, {lat:fix.lat,lon:fix.lon,accuracy:fix.accuracy})
  localStorage.setItem("flarexTicket", JSON.stringify(ticket))
  track()
  update(true)
}
if (ticket) { track(); update() }

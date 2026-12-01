"use strict";
const byId = id => document.getElementById(id);
const value = v => v == null || v === "" ? "Unreported" : String(v);
const stamp = v => {
  if (!v) return "—";
  const date = new Date(typeof v === "number" ? v * 1000 : v);
  return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString();
};
const duration = seconds => {
  if (!Number.isFinite(seconds)) return "—";
  return Math.floor(seconds / 3600) + "h " + Math.floor(seconds / 60) % 60 + "m";
};
let listing = [];
let refreshing = false;
const settingsForm = document.querySelector('form[data-action="settings"]');
const notice = text => { byId("message").textContent = text; };

function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
function button(label, handler) {
  const node = element("button", label);
  node.type = "button";
  node.addEventListener("click", handler);
  return node;
}
async function mutate(route, data, control) {
  control.disabled = true;
  try {
    const res = await fetch("/api/" + route, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(data)});
    const result = await res.json();
    if (!res.ok) throw Error(result.error || "Action failed");
    if (route === "players/enroll") {
      byId("credential").textContent = JSON.stringify(result, null, 2);
      byId("receipt").hidden = false;
    }
    notice(result.backup ? "Backup created • " + result.backup : "Saved.");
    await refresh();
  } catch (e) { notice(e.message); }
  finally { control.disabled = false; }
}
function setWorldFields() {
  const selected = listing.find(w => w.world === settingsForm.elements.world.value);
  settingsForm.elements.map.value = selected?.map || "";
  settingsForm.elements.hour.value = selected?.hour ?? "";
}
function render(s) {
  byId("online").textContent = "Online";
  byId("client-download").hidden = !s.client_archive_available;
  byId("client-unavailable").hidden = !!s.client_archive_available;
  byId("build").textContent = "Version " + value(s.version) + "  ·  Commit " + value(s.git_revision)
    + "  ·  Uptime " + duration(s.uptime_seconds) + "  ·  Active map " + value(s.active_map);
  byId("world").textContent = value(s.world);
  byId("revision").textContent = value(s.world_revision);
  const sessions = s.connected_players || [];
  byId("count").textContent = sessions.length;
  byId("errors").textContent = value(s.connection_errors);
  const rows = byId("sessions"); rows.replaceChildren();
  for (const p of sessions) {
    const row = document.createElement("tr");
    const pos = Array.isArray(p.position_mm) ? p.position_mm.map(x => (x/1000).toFixed(2)).join(", ") + " m" : "Unreported";
    const angle = p.heading_centideg == null ? "—" : (p.heading_centideg/100).toFixed(2) + "°";
    for (const cell of [p.player, (p.authenticated ? "Authenticated" : "Unverified") + "\n" + duration(p.duration_seconds),
      stamp(p.last_heartbeat), value(p.client_version) + "\nSteam build " + value(p.steam_build),
      value(p.world ?? s.world) + "\n" + value(p.level),
      value(p.vehicle_model) + "\n" + (p.vehicle_id || "No registered vehicle"),
      pos + "\n" + angle, stamp(p.last_telemetry)]) row.append(element("td", cell));
    rows.append(row);
  }
  if (!sessions.length) {
    const row = document.createElement("tr"), cell = element("td","No connected players.");
    cell.colSpan = 8; row.append(cell); rows.append(row);
  }
  const packets = byId("packets"); packets.replaceChildren();
  for (const [label, group] of [["Connected",sessions],["Previous session",s.previous_sessions || []]]) {
    for (const session of group) {
      const row = document.createElement("tr"), counts = session.packet_counts || {};
      for (const cell of [session.player,label,stamp(session.last_packet_at),value(session.last_protocol),
        value(session.accepted_packets),[counts.SRW1 || 0,counts.SRP1 || 0,counts.SRM1 || 0].join(" / ")]) {
        row.append(element("td",cell));
      }
      packets.append(row);
    }
  }
  if (!packets.children.length) {
    const row = document.createElement("tr"), cell = element("td","No packet history for this world.");
    cell.colSpan = 6; row.append(cell); packets.append(row);
  }
  const checkpoints = byId("checkpoints"); checkpoints.replaceChildren();
  for (const entry of s.checkpoint_activity || []) {
    const row = element("div",""); row.className = "line";
    row.append(element("span",entry.player + " · " + entry.response_count + " successful responses"),
      element("span",entry.method + " " + entry.endpoint),element("time",stamp(entry.last_response_at)));
    checkpoints.append(row);
  }
  if (!checkpoints.children.length) checkpoints.textContent = "No checkpoint activity for this world.";
  listing = s.worlds || [];
  const worlds = byId("worlds"); worlds.replaceChildren();
  for (const w of listing) {
    const row = element("div", ""); row.className = "line";
    row.append(element("span", w.world + " · revision " + w.revision + " · " + (w.maps || []).join(", ")));
    if (w.world !== s.world) {
      row.append(button("Select", e => mutate("worlds/select",{world:w.world},e.currentTarget)));
    } else { row.append(element("b","Active")); }
    worlds.append(row);
  }
  const selector = settingsForm.elements.world, old = selector.value;
  selector.replaceChildren(...listing.map(w => new Option(w.world,w.world)));
  selector.value = listing.some(w => w.world === old) ? old : s.world;
  if (old !== selector.value) setWorldFields();
  const roster = byId("roster"); roster.replaceChildren();
  for (const id of s.enrolled_players || []) {
    const row = element("div",""); row.className = "line"; row.append(element("span",id));
    if (sessions.some(p => p.player === id))
      row.append(button("Disconnect",e => mutate("players/disconnect",{player:id},e.currentTarget)));
    row.append(button("Revoke",e => {
      if (window.confirm("Revoke the credential for " + id + "?")) mutate("players/revoke",{player:id},e.currentTarget);
    })); roster.append(row);
  }
  if (!roster.children.length) roster.textContent = "No enrolled players.";
  const events = byId("events"); events.replaceChildren();
  for (const ev of (s.recent_events || []).slice(0,75)) {
    const line = element("div",""); line.className = "line";
    line.append(element("span", value(ev.event)),element("time",stamp(ev.timestamp)));
    events.append(line);
  }
  if (!events.children.length) events.textContent = "No events recorded.";
}
async function refresh() {
  if (refreshing) return;
  refreshing = true;
  try {
    const res = await fetch("/api/status", {cache:"no-store"});
    if (!res.ok) throw Error("Status unavailable (" + res.status + ")");
    render(await res.json());
  } catch (e) { byId("online").textContent = "Offline · showing last update"; notice(e.message); }
  finally { refreshing = false; }
}
for (const form of document.querySelectorAll("form[data-action]")) {
  form.addEventListener("submit", e => {
    e.preventDefault(); const data = Object.fromEntries(new FormData(form));
    if ("hour" in data) data.hour = Number(data.hour);
    mutate(form.dataset.action,data,form.querySelector("button"));
  });
}
settingsForm.elements.world.addEventListener("change",setWorldFields);
byId("hide-key").addEventListener("click",() => { byId("credential").textContent = ""; byId("receipt").hidden = true; });
byId("save-enrollment").addEventListener("click",() => {
  const text = byId("credential").textContent;
  if (!text) return;
  const url = URL.createObjectURL(new Blob([text + "\n"], {type:"application/json"}));
  const link = document.createElement("a");
  link.href = url;
  link.download = "enrollment.json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});
byId("refresh").addEventListener("click",refresh);
refresh();
setInterval(refresh,5000);

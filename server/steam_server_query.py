"""A bounded, direct Steam server-browser query with an unlisted loopback control."""
import ctypes as c
import json
import socket
import time


# Public ISteamMatchmakingPingResponse methods in Valve's declared order.
class PingMethods(c.Structure):
    Responded = c.CFUNCTYPE(None, c.c_void_p, c.c_void_p)
    Failed = c.CFUNCTYPE(None, c.c_void_p)
    _fields_ = [("responded", Responded), ("failed", Failed)]


class PingResponse(c.Structure):
    _fields_ = [("methods", c.POINTER(PingMethods))]


INFO_QUERY = b"\xff\xff\xff\xffTSource Engine Query\x00"


def query(bind, servers, endpoint, listener=None):
    outcomes = []
    methods = PingMethods()
    methods.responded = PingMethods.Responded(lambda this, details: outcomes.append("responded"))
    methods.failed = PingMethods.Failed(lambda this: outcomes.append("failed"))
    response = PingResponse(c.pointer(methods))
    ping = bind("SteamAPI_ISteamMatchmakingServers_PingServer", c.c_int, c.c_void_p,
                c.c_uint32, c.c_uint16, c.POINTER(PingResponse))
    cancel = bind("SteamAPI_ISteamMatchmakingServers_CancelServerQuery", None, c.c_void_p, c.c_int)
    pump = bind("SteamAPI_RunCallbacks", None)
    handle = ping(servers, *endpoint, c.byref(response))
    if handle == -1:
        raise RuntimeError("Steam returned an invalid server query handle")
    requests = 0
    deadline = time.monotonic() + 20
    try:
        while not outcomes and time.monotonic() < deadline:
            pump()
            if listener is not None:
                try:
                    data, source = listener.recvfrom(512)
                except BlockingIOError:
                    pass
                else:
                    if data == INFO_QUERY and source[0] == "127.0.0.1":
                        requests += 1
            time.sleep(.025)
    finally:
        if not outcomes:
            cancel(servers, handle)
    return outcomes[0] if outcomes else "deadline", requests


def verify_private_server(bind, endpoint):
    if c.sizeof(c.c_void_p) != 8:
        raise RuntimeError("The server-browser experiment requires 64-bit Windows Python")
    servers = bind("SteamAPI_SteamMatchmakingServers_v002", c.c_void_p)()
    if not servers:
        raise RuntimeError("Steam matchmaking servers interface unavailable")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as listener:
        listener.bind(("127.0.0.1", 0))
        listener.setblocking(False)
        result, count = query(bind, servers, (0x7f000001, listener.getsockname()[1]), listener)
    print(json.dumps({"silent_loopback_callback": result, "loopback_A2S_INFO_requests": count}), flush=True)
    if result != "failed" or not count:
        raise RuntimeError("Expected a local discovery request and failed-response callback on silent loopback")
    target, _ = query(bind, servers, endpoint)
    print(json.dumps({"private_endpoint_callback": target}), flush=True)

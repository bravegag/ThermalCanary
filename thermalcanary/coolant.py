"""Read the LINK AIO's Celsius value from the local OpenLinkHub service."""
import http.client
import json

_MAX_BYTES = 4 * 1024 * 1024


def link_temperature(payload):
    """Only a single identified AIO is safe to label as coolant."""
    hubs = payload.get('devices') if isinstance(payload, dict) else None
    if not isinstance(hubs, dict):
        return None
    found = []
    for hub in hubs.values():
        if not isinstance(hub, dict):
            continue
        device = hub.get('GetDevice')
        if not isinstance(device, dict):
            continue
        product = device.get('product') or hub.get('Product')
        if 'link system hub' not in str(product).lower():
            continue
        channels = device.get('devices')
        if not isinstance(channels, dict):
            continue
        for channel in channels.values():
            if isinstance(channel, dict) and channel.get('AIO') is True:
                found.append(channel.get('temperature'))
    if len(found) == 1 and type(found[0]) in (int, float) and 0 < found[0] < 100:
        return float(found[0])
    return None


def read_coolant():
    # Run only on the sensor thread. No proxy, redirects, writes or USB access.
    conn = http.client.HTTPConnection('127.0.0.1', 27003, timeout=0.5)
    try:
        conn.request('GET', '/api/devices/')
        with conn.getresponse() as response:
            if response.status != 200:
                return None
            body = response.read(_MAX_BYTES + 1)
            if len(body) <= _MAX_BYTES:
                return link_temperature(json.loads(body))
    except (OSError, http.client.HTTPException, ValueError, RecursionError):
        pass
    finally:
        conn.close()
    return None

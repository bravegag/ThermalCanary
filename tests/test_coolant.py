import json
import pytest
from thermalcanary.coolant import link_temperature, read_coolant
from thermalcanary.sensor import SensorWorker


def devices(temp):
    return {'devices': {
        'A': {'Product': 'COMMANDER CORE XT', 'GetDevice': {'devices': {
            '1': {'IsTemperatureProbe': True, 'temperature': 31.8}}}},
        'B': {'Product': 'iCUE LINK System Hub', 'GetDevice': {'devices': {
            '1': {'AIO': False, 'temperature': 25},
            '2': {'AIO': True, 'temperature': temp}}}},
    }}


def test_only_one_aio():
    payload = devices(38.5)
    assert link_temperature(payload) == 38.5
    channels = payload['devices']['B']['GetDevice']['devices']
    channels['3'] = {'AIO': True, 'temperature': 34}
    assert link_temperature(payload) is None
    del payload['devices']['B']
    assert link_temperature(payload) is None


@pytest.mark.parametrize('value', [None, True, -5, 0, '38', float('nan'), 100])
def test_bad_sensor_values(value):
    assert link_temperature(devices(value)) is None


def test_read_only_local_api(mocker):
    http = mocker.patch('thermalcanary.coolant.http.client.HTTPConnection')
    conn = http.return_value
    response = conn.getresponse.return_value.__enter__.return_value
    response.status = 200
    response.read.return_value = json.dumps(devices(37.2)).encode()
    assert read_coolant() == 37.2
    http.assert_called_once_with('127.0.0.1', 27003, timeout=0.5)
    conn.request.assert_called_once_with('GET', '/api/devices/')
    response.read.return_value = b'not json'
    assert read_coolant() is None
    conn.request.side_effect = TimeoutError()
    assert read_coolant() is None
    assert conn.close.call_count == 3


def test_coolant_polling_starts_automatically(tmp_config, mocker):
    read = mocker.patch('thermalcanary.sensor.read_coolant', side_effect=[38.5, None, 36.3])
    clock = mocker.patch('thermalcanary.sensor.time')
    clock.monotonic.side_effect = [0, .1, 1, 2]
    worker = SensorWorker(tmp_config)
    mocker.patch.object(worker, '_cpu_temp', return_value=77)
    samples = []
    worker.coolant.connect(samples.append)
    for _ in range(4):
        worker._poll()
    assert read.call_count == 3
    assert samples == [38.5, None, 36.3]

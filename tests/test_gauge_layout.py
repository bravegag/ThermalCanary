import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QBoxLayout, QDialog

from thermalcanary.app import ThermalCanary
from thermalcanary.config import Config


@pytest.fixture
def panel(qtbot, tmp_config, mocker):
    # Exercise the real window without a tray icon or hardware polling.
    mocker.patch('thermalcanary.app.TrayController').return_value.tray = None
    mocker.patch('thermalcanary.app.QThread.start')
    w = ThermalCanary(tmp_config)
    qtbot.addWidget(w)
    w.resize(480, 800)
    w.show()
    return w


def test_fixed_gauges(panel, qtbot):
    box = panel._gauge_area.layout()
    assert box.direction() == QBoxLayout.Direction.TopToBottom
    assert box.count() == 3
    assert [box.itemAt(i).widget() for i in range(3)] == [
        panel.g_cpu_t, panel.g_coolant, panel.g_cpu_u]
    assert not panel.grab().isNull()
    assert panel.g_cpu_t.width() > 400
    for key in (Qt.Key.Key_6, Qt.Key.Key_2, Qt.Key.Key_3):
        qtbot.keyClick(panel, key)
        assert box.count() == 3
    panel.resize(800, 480)
    assert box.direction() == QBoxLayout.Direction.LeftToRight
    panel.resize(720, 1280)
    assert box.direction() == QBoxLayout.Direction.TopToBottom


@pytest.mark.parametrize('old_count', [2, 3, 6])
def test_old_preferences_cannot_override_dashboard(qtbot, tmp_config, mocker, old_count):
    mocker.patch('thermalcanary.app.TrayController').return_value.tray = None
    mocker.patch('thermalcanary.app.QThread.start')
    tmp_config.set('gauge_count', old_count)
    tmp_config.set('gauge_order', ['ram', 'vram', 'gpu_temp'])
    tmp_config.save_now()
    w = ThermalCanary(Config())
    qtbot.addWidget(w)
    assert w._gauges == [w.g_cpu_t, w.g_coolant, w.g_cpu_u]


def test_coolant_recovers(panel):
    w = panel
    w._on_coolant(38.5)
    assert w.g_coolant._cur == 38.5
    assert not w.g_coolant._unavailable
    w._on_coolant(None)
    assert w.g_coolant._unavailable
    w._on_coolant(36.3)
    assert w.g_coolant._cur == 36.3
    assert not w.g_coolant._unavailable


@pytest.mark.parametrize('key, value, hex_color', [
    ('g_cpu_t', 30, '#43d8ff'), ('g_cpu_t', 82, '#ff9a43'),
    ('g_cpu_t', 95, '#ff5168'), ('g_coolant', 38, '#53ef9e'),
    ('g_coolant', 42, '#ffdc59'), ('g_coolant', 50, '#ff5168'),
    ('g_cpu_u', 0, '#4fe9d6'), ('g_cpu_u', 100, '#ea88ff'),
])
def test_large_color_scales(panel, key, value, hex_color):
    gauge = getattr(panel, key)
    assert gauge._color_for(value / gauge.hi).name() == hex_color


def test_coolant_number_is_colored_and_unavailable_clears_it(panel):
    gauge = panel.g_coolant
    panel._on_coolant(38.5)
    color = gauge._color_for(38.5 / gauge.hi)
    assert color not in (gauge._color_for(38 / gauge.hi), gauge._color_for(42 / gauge.hi))

    def matching_pixels():
        image = gauge.grab().toImage()
        w, h = image.width(), image.height()
        # Sample the number alone, excluding the label, unit and arc.
        return sum(image.pixelColor(x, y).name() == color.name()
                   for x in range(w * 2 // 5, w * 3 // 5)
                   for y in range(h * 2 // 5, h * 3 // 5))

    assert matching_pixels() > 0
    panel._on_coolant(None)
    assert matching_pixels() == 0


@pytest.mark.parametrize('default', [None, 0])
def test_reset_keeps_panel_and_favourite(panel, tmp_config, mocker, default):
    tmp_config.set('default_screen_index', default)
    mocker.patch.object(QDialog, 'exec', return_value=QDialog.DialogCode.Accepted)
    panel._sidebar._reset()
    assert panel._gauge_area.layout().count() == 3
    assert tmp_config.get('default_screen_index') == default


@pytest.mark.parametrize('width,height', [(720, 1280), (480, 800), (600, 1024), (1280, 720)])
def test_large_readings_fill_rows_without_clipping(panel, qtbot, width, height):
    panel.resize(width, height)
    qtbot.waitUntil(lambda: abs(panel.g_cpu_t.width() - (width // 3 if width > height else width)) < 2)
    panel.g_cpu_t.set_sample(100)
    panel._on_coolant(38.5)
    panel.g_cpu_u.set_sample(100)
    for gauge in panel._gauges:
        gauge._blink_on = False  # Suppress the colored arc for pixel measurements.
        image = gauge.grab().toImage()
        w, h = image.width(), image.height()
        expected = gauge._color_for(gauge._cur / gauge.hi).name()
        # The middle band excludes both the label and unit.
        size = min(w, h)
        ink = [(x, y) for x in range(0, w, 3)
               for y in range(int(h/2 - size*.25), int(h/2 + size*.25), 3)
               if image.pixelColor(x, y).name() == expected]
        xs, ys = zip(*ink)
        assert max(xs) - min(xs) > .60*w
        assert max(ys) - min(ys) > (.35 if w > h else .29) * size
        assert min(xs) > .06*w and max(xs) < .94*w
        assert min(ys) > h/2 - .24*size and max(ys) < h/2 + .24*size

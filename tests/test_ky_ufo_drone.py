import unittest
from unittest.mock import patch, MagicMock
import os
import sys
import time

# Load the plugin
import importlib.util
plugin_path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'plugins', 'ky_ufo_drone.py'))
spec = importlib.util.spec_from_file_location("ky_ufo_drone", plugin_path)
ky_ufo_drone = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ky_ufo_drone)

class TestKYUFODrone(unittest.TestCase):
    def setUp(self):
        # Reset controller state
        ky_ufo_drone._controller = ky_ufo_drone.StandaloneDroneController(mode="SIMULATION")

    def tearDown(self):
        if ky_ufo_drone._controller:
            ky_ufo_drone._controller._stop_hover()

    def test_default_mode_is_simulation(self):
        self.assertEqual(ky_ufo_drone._controller.mode, "SIMULATION")

    @patch('socket.socket')
    @patch('time.sleep')  # mock sleep to avoid the 4s countdown in tests
    def test_takeoff_stays_in_simulation_when_real_mode_is_blocked(self, mock_sleep, mock_socket):
        mock_player = MagicMock()

        # Physical transmission is disabled by default; a request to enable REAL
        # mode must be refused even when confirm_physical is supplied.
        mode_result = ky_ufo_drone._controller.set_mode("REAL")
        self.assertFalse(mode_result["success"])
        self.assertEqual(ky_ufo_drone._controller.mode, "SIMULATION")

        res_str = ky_ufo_drone.run(
            {"intent": "take off", "confirm_physical": True},
            player=mock_player,
        )

        # No UDP packet should leave the machine in the default safe mode.
        mock_socket.assert_not_called()

        logged = [call.args[0] for call in mock_player.write_log.call_args_list]
        self.assertTrue(any("Pre-Flight Calibration" in line for line in logged))
        for count in (3, 2, 1):
            self.assertTrue(any(f"Takeoff in {count}" in line for line in logged))
        self.assertGreaterEqual(mock_sleep.call_count, 4)

        self.assertIn("Transmission: False", res_str)
        self.assertIn("AIRBORNE", res_str)

        # The simulated drone still enters a hovering state.
        self.assertTrue(ky_ufo_drone._controller.state["hovering"])
        self.assertIsNotNone(ky_ufo_drone._controller._hover_thread)

    @patch('socket.socket')
    @patch('time.sleep')
    def test_land_stops_hover(self, mock_sleep, mock_socket):
        # First takeoff
        ky_ufo_drone._controller.set_mode("REAL")
        ky_ufo_drone.run({"intent": "take off", "confirm_physical": True})
        self.assertTrue(ky_ufo_drone._controller.state["airborne"])

        # Then land
        res_str = ky_ufo_drone.run({"intent": "land", "confirm_physical": True})
        self.assertIn("GROUNDED", res_str)
        self.assertFalse(ky_ufo_drone._controller.state["airborne"])
        self.assertFalse(ky_ufo_drone._controller.state["hovering"])
        self.assertIsNone(ky_ufo_drone._controller._hover_thread)

    @patch('socket.socket')
    def test_no_automatic_takeoff_at_startup(self, mock_socket):
        res_str = ky_ufo_drone.run({"intent": "status"})
        self.assertIn("GROUNDED", res_str)
        mock_socket.assert_not_called()
        self.assertFalse(ky_ufo_drone._controller.state["airborne"])

if __name__ == "__main__":
    unittest.main()

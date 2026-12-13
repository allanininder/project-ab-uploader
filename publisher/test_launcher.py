import tempfile,unittest,sys,tkinter as tk
from pathlib import Path
from unittest.mock import patch
import platform_app as app

class LauncherTest(unittest.TestCase):
    def test_no_console_missing_and_bad_options(self):
        with patch.object(sys,'stderr',None),patch.object(sys,'stdout',None):
            self.assertIsNone(app.parse_options([]).platform)
            with self.assertRaises(ValueError):app.parse_options(['--platform','bad'])
            with self.assertRaises(ValueError):app.parse_options(['--unknown'])
    def test_picker_launches_only_selected_station(self):
        root=tk.Tk();root.withdraw()
        try:
            app.platform_picker(root)
            buttons=[w for w in root.winfo_children()[0].winfo_children() if w.winfo_class()=='TButton']
            with patch.object(app.subprocess,'Popen') as launch:
                self.assertEqual(len(buttons),5)
                for button,platform in zip(buttons,app.COMPLETED):
                    button.invoke();self.assertEqual(launch.call_args.args[0][-2:],['--platform',platform])
                    self.assertEqual(launch.call_args.kwargs['env']['PYINSTALLER_RESET_ENVIRONMENT'], '1')
        finally:root.destroy()

    def test_tiktok_reconnect_opens_studio(self):
        root=tk.Tk();root.withdraw()
        try:
            with tempfile.TemporaryDirectory() as temp, patch.object(app,'open_platform') as open_edge:
                station=app.App(root,'TikTok',Path(temp))
                self.assertEqual(station.first.get(),'24')
                station.connect()
                open_edge.assert_called_once_with('https://www.tiktok.com/tiktokstudio/upload')
        finally:root.destroy()

if __name__=='__main__':unittest.main()

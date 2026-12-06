import pyvisa
import matplotlib.pyplot as plt
import matplotlib.widgets as mwidgets
import time
from pathlib import Path


class PM100USB:

    def __init__(self, avg_count=100):
        self.avg_count = avg_count   # hardware averaging (1–3000); higher = smoother but slower
        self._rm = None
        self._inst = None
        self.max_power = 0.0

    # --- connection ---

    def connect(self):
        self._rm = pyvisa.ResourceManager("@py")
        resources = self._rm.list_resources()
        # 0x1313 = 4883 (decimal) — pyvisa-py reports decimal IDs
        thorlabs = [r for r in resources if "1313" in r or "4883" in r]
        if not thorlabs:
            raise RuntimeError(f"No Thorlabs device found. Detected: {list(resources)}")
        self._inst = self._rm.open_resource(thorlabs[0])
        self._inst.timeout = 5000
        idn = self._inst.query("*IDN?").strip()
        print(f"Connected: {idn}")

        self._inst.write("CONF:POW")
        self._inst.write("SENS:POW:RANG:AUTO ON")
        self._inst.write(f"SENS:AVER:COUN {self.avg_count}")
        print(f"Averaging: {self.avg_count} samples")
        return self

    def disconnect(self):
        if self._inst:
            self._inst.close()
            self._inst = None
        if self._rm:
            self._rm.close()
            self._rm = None
        print("Power meter disconnected.")

    def __enter__(self):
        return self.connect()

    def __exit__(self, *args):
        self.disconnect()

    # --- measurement ---

    def read_power(self):
        val = float(self._inst.query("READ?").strip())
        if val > self.max_power:
            self.max_power = val
        return val

    def reset_max(self):
        self.max_power = 0.0
        print("Max power reset.")

    # --- live display ---

    def live(self, interval_ms=200, history_s=60):
        max_points = int(history_s * 1000 / interval_ms)

        fig, ax = plt.subplots(figsize=(10, 5))
        plt.subplots_adjust(bottom=0.18)

        times, powers = [], []
        t0 = time.time()

        (line,) = ax.plot([], [], color="royalblue", linewidth=1.5, label="Power")
        max_line = ax.axhline(0, color="crimson", linestyle="--", linewidth=1.2, label="Max")

        ax.set_xlabel("Time (s)")
        ax.set_ylabel("Power")
        ax.set_title("PM100USB + S405C — Live Power  |  Supercontinuum")
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(loc="upper left")

        info = ax.text(
            0.98, 0.95, "", transform=ax.transAxes, fontsize=13,
            verticalalignment="top", horizontalalignment="right",
            fontfamily="monospace",
            bbox=dict(boxstyle="round", facecolor="white", alpha=0.7),
        )

        # Reset button
        ax_btn = plt.axes([0.42, 0.04, 0.16, 0.07])
        btn = mwidgets.Button(ax_btn, "Reset Max  [r]", color="lightyellow", hovercolor="gold")
        btn.on_clicked(lambda _: self.reset_max())

        fig.canvas.mpl_connect("key_press_event", lambda e: self.reset_max() if e.key == "r" else None)

        print("Live display running. Press 'r' or click Reset Max. Close window to stop.")
        plt.ion()

        try:
            while plt.fignum_exists(fig.number):
                p = self.read_power()
                t = time.time() - t0
                times.append(t)
                powers.append(p)

                if len(times) > max_points:
                    times.pop(0)
                    powers.pop(0)

                line.set_data(times, powers)
                max_line.set_ydata([self.max_power, self.max_power])
                ax.relim()
                ax.autoscale_view()
                info.set_text(f"Now: {self._fmt(p)}\nMax: {self._fmt(self.max_power)}")

                fig.canvas.draw_idle()
                plt.pause(interval_ms / 1000)

        except KeyboardInterrupt:
            pass
        finally:
            plt.ioff()
            plt.show()

    @staticmethod
    def _fmt(watts):
        if watts >= 1e-3:
            return f"{watts * 1e3:.4f} mW"
        elif watts >= 1e-6:
            return f"{watts * 1e6:.4f} µW"
        else:
            return f"{watts * 1e9:.4f} nW"


if __name__ == "__main__":
    with PM100USB(avg_count=100) as pm:  # increase avg_count for smoother reading
        pm.live(interval_ms=200)

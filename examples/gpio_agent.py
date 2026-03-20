"""
PaiClawMini Example — GPIO Agent for Raspberry Pi

An AI agent that can read and control GPIO pins.
Use for home automation, sensor reading, LED control, etc.

NOTE: Requires running as root or with gpio group permissions.
"""

import asyncio
from paiclawmini import Agent, LLMClient, tool


# Custom GPIO tools with more control
@tool(name="blink_led", description="Blink an LED on a GPIO pin", category="hardware")
def blink_led(pin: int, count: int = 3) -> str:
    """Blink an LED on the specified GPIO pin."""
    import time
    from pathlib import Path

    gpio_path = Path(f"/sys/class/gpio/gpio{pin}")

    # Export and set direction
    try:
        if not gpio_path.exists():
            Path("/sys/class/gpio/export").write_text(str(pin))
        (gpio_path / "direction").write_text("out")
    except Exception as e:
        return f"Error setting up GPIO {pin}: {e}"

    # Blink
    for i in range(count):
        (gpio_path / "value").write_text("1")
        time.sleep(0.3)
        (gpio_path / "value").write_text("0")
        time.sleep(0.3)

    return f"Blinked LED on GPIO {pin} {count} times"


@tool(name="read_sensor", description="Read a digital sensor on a GPIO pin", category="hardware")
def read_sensor(pin: int, samples: int = 5) -> str:
    """Read a digital sensor multiple times and report the values."""
    import time
    from pathlib import Path

    gpio_path = Path(f"/sys/class/gpio/gpio{pin}")
    try:
        if not gpio_path.exists():
            Path("/sys/class/gpio/export").write_text(str(pin))
        (gpio_path / "direction").write_text("in")
    except Exception as e:
        return f"Error setting up GPIO {pin}: {e}"

    readings = []
    for _ in range(samples):
        val = (gpio_path / "value").read_text().strip()
        readings.append(int(val))
        time.sleep(0.1)

    high = sum(readings)
    return f"GPIO {pin}: {samples} samples, {high} HIGH, {samples - high} LOW"


async def main():
    from paiclawmini.tools.stdlib import system_info, gpio_read, gpio_write

    agent = Agent(
        name="gpio-agent",
        role="Raspberry Pi Hardware Controller",
        instructions=(
            "You control GPIO pins on a Raspberry Pi. You can read sensors, "
            "blink LEDs, and monitor system health. Always check the pin number "
            "before writing to avoid damage. Common LED pins: 17, 18, 27."
        ),
        tools=[system_info, gpio_read, gpio_write, blink_led, read_sensor],
        llm=LLMClient(),
    )

    result = await agent.run("Check the system temperature and report it")
    print(f"Output: {result.output}")


if __name__ == "__main__":
    asyncio.run(main())

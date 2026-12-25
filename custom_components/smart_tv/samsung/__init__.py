"""What a Samsung TV speaks on the local network.

This package is the only place that knows the wire. It takes an aiohttp session
and a host, returns typed models and raises typed errors, and it imports nothing
from Home Assistant, so it can be tested, and one day published, on its own.
"""

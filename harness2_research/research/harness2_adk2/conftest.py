"""Vendored upstream tests are immutable reference assets, not ADK pilot tests.

The pilot tests explicitly exercise the pinned method. Upstream's CLI/provider
suite needs its own checkout/dependencies; run it separately when appropriate.
"""
collect_ignore = ['vendor']

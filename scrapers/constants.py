"""Constants shared by the scraper modules."""

MAX_PROFILE_FAILED_RUNS = 3
"""Runs a dog's AI profile may fail before the backlog stops retrying it (#633).

Each failure costs the retry handler's attempts and a Sentry event, so a dog
that always fails would do both on every run, oldest first, ahead of newer dogs.
"""

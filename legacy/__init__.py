"""Legacy Ganges International AOC components retained for reference and reuse.

The booking stress engine solves a different problem from the new passenger
demand simulator: it tests PostgreSQL transaction safety under concurrency.
It is kept isolated here so the simulation engine never depends on it.
"""

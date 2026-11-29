---
trigger: always_on
---

# Portable Code & Performance Tuning Rule

Write portable, cross-machine code by default. Only tune to specific hardware when the user explicitly provides machine specs for performance optimization.

## Default: Portable, Cross-Machine Code (No Host Hardcoding)

- **Paths & Filesystem**: Never hardcode user-specific absolute paths, usernames, or drive letters (e.g., `C:\Users\...`, `D:\...`, `/Users/...`). Use project-relative paths, cross-platform path APIs (`path.join`, `pathlib.Path`), environment variables, or configuration files.
- **OS & Shell**: Avoid Windows-only or POSIX-only assumptions (hardcoded `\` or `/` separators, CRLF/LF assumptions, platform-specific shell built-ins) unless the project explicitly targets a single OS. Prefer cross-platform libraries/scripts or clean OS-specific adapters.
- **Hardware & Resources**: Never hardcode thread/worker counts, CPU core counts, RAM ceilings, batch sizes, or GPU-only assumptions tailored to the current machine. Detect capabilities dynamically at runtime (e.g., CPU count, available GPU/MPS/CPU fallback) and expose tunables via config/env with conservative defaults that run reliably on modest machines.
- **Environment & Secrets**: Never hardcode local ports, hostnames, tool/binary install paths, database URLs, or credentials. Load them from environment variables or config files, and update `.env.example` whenever new environment variables are introduced.

## Exception: Performance Tuning for User-Specified Machine Specs

- **Follow Provided Specs**: When the user explicitly specifies target hardware/environment specs (CPU, RAM, GPU/VRAM, OS, storage, or latency/throughput targets) to optimize performance for a project, design and tune the implementation specifically for that profile (e.g., worker pools, batch sizes, VRAM/RAM budgets, precision/quantization, caching, concurrency, hardware acceleration).
- **Keep Tunables Centralized**: Even when tuning for specific hardware, place hardware-tuned parameters in a clearly documented config, preset profile, or environment layer—with safe fallback/auto-detection for other machines—rather than scattering magic numbers across business logic.

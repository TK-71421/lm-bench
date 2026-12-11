# Laptop GPU data point

Same llama-bench test as the EC2 baseline (`-p 64,512 -n 128 -r 5`), all layers on the GPU (`-ngl 99`).

- GPU: NVIDIA GeForce GTX 1650 Ti (4 GB, Turing), driver 596.36
- llama.cpp b12600, Windows CUDA 12.4 build
- Files: Q4_K_M and Q8_0 of every model (Mamba-130M: Q4_K_M only)

Served by `GET /api/reference/llama-bench?hardware=laptop-gpu`.

# Project Backlog - Sniper V4.2+

This document tracks upcoming tasks and optimizations for the Smart Stock Selector system.

## High Priority

*(None currently - all high-priority stabilization tasks completed in V4.2)*

## Low Priority / Experimental

- [ ] **LLM Market Commentary**: Use an LLM to generate automated market sentiment analysis based on news feeds.

---

## ✅ Completed (Recent Highlights)

- [x] **Dockerization**: `Dockerfile` and `docker-compose.yml`; the container seeds the offline demo on first start.
- [x] **AI Core Refactoring**: Split `core/ai.py` into modular package structure (`trainer.py`, `predictor.py`).
- [x] **CI Integration**: Established GitHub Actions for automated `pytest` verification.
- [x] **Universal Logging**: Centralized logging system with rotation and alert hooks.
- [x] **Taiwan Stock Optimization**: Refined all data pipelines for 100% TWSE focus.

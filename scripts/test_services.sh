#!/usr/bin/env bash
set -e
curl -fsS http://localhost:8000/health
printf '\n'
curl -fsS http://localhost:8100/health
printf '\n'
curl -fsS http://localhost:8100/.well-known/agent.json
printf '\n'

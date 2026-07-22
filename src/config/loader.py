"""
Configuration loader for SSMSA.

Loads settings from YAML files and environment variables.
"""

import os
import yaml
import logging
from pathlib import Path
from typing import Dict, Any
from dotenv import load_dotenv

logger = logging.getLogger("ssmsa.config")


class ConfigLoader:
    """Loads and merges configuration from YAML files and environment variables."""

    def __init__(self, custom_config_path: str | None = None):
        self._config_dir = Path(__file__).parent
        load_dotenv(Path(__file__).parent.parent.parent / ".env")
        self._custom_config_path = custom_config_path

    def load(self) -> Dict[str, Any]:
        """Load and merge all configuration files."""
        config = {}

        # Load settings.yaml
        settings_path = self._config_dir / "settings.yaml"
        if settings_path.exists():
            with open(settings_path) as f:
                config = yaml.safe_load(f)
                logger.info(f"Loaded settings from {settings_path}")
        else:
            logger.warning(f"settings.yaml not found at {settings_path}")

        # Load playbooks.yaml
        playbooks_path = self._config_dir / "playbooks.yaml"
        if playbooks_path.exists():
            with open(playbooks_path) as f:
                config["playbooks_config"] = yaml.safe_load(f)
                logger.info(f"Loaded playbooks from {playbooks_path}")

        # Load custom config if provided
        if self._custom_config_path:
            custom_path = Path(self._custom_config_path)
            if custom_path.exists():
                with open(custom_path) as f:
                    custom = yaml.safe_load(f)
                    self._deep_merge(config, custom)
                    logger.info(f"Merged custom config from {custom_path}")

        # Override with environment variables
        self._apply_env_overrides(config)

        return config

    def _apply_env_overrides(self, config: Dict[str, Any]):
        """Apply environment variable overrides to config."""
        env_map = {
            "AGENT_LOG_LEVEL": ("agent", "log_level"),
            "AGENT_LLM_PROVIDER": ("agent", "llm", "provider"),
            "AGENT_LLM_MODEL": ("agent", "llm", "model"),
            "OPENAI_API_KEY": ("agent", "llm", "api_key"),
            "ANTHROPIC_API_KEY": ("agent", "llm", "anthropic_api_key"),
            "DEEPSEEK_API_KEY": ("agent", "llm", "deepseek_api_key"),
            "DATABASE_URL": ("database", "url"),
            "SLACK_BOT_TOKEN": ("notifications", "slack_token"),
            "PROMETHEUS_PORT": ("monitoring", "prometheus_port"),
        }

        for env_var, config_path in env_map.items():
            value = os.getenv(env_var)
            if value:
                target = config
                for key in config_path[:-1]:
                    target = target.setdefault(key, {})
                target[config_path[-1]] = value

        # Also store raw env vars for direct access
        config["env"] = dict(os.environ)

    def _deep_merge(self, base: Dict, overlay: Dict):
        """Recursively merge overlay dict into base dict."""
        for key, value in overlay.items():
            if key in base and isinstance(base[key], dict) and isinstance(value, dict):
                self._deep_merge(base[key], value)
            else:
                base[key] = value
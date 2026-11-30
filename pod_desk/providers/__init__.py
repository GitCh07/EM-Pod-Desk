"""Provider registry. A provider is a package `pod_desk.providers.<name>` exposing `Provider(cfg)`.
Swapping data vendors is one line in config.toml (`provider = "<name>"`); scoring never imports a source."""
import importlib


def get_provider(name, cfg):
    try:
        mod = importlib.import_module(f"{__name__}.{name}")
    except ModuleNotFoundError as e:
        raise ValueError(f"Unknown provider '{name}': no package pod_desk/providers/{name}/") from e
    return mod.Provider(cfg)

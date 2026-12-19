import hashlib
import os

from language import MODEL_PATH

REVISION = "7ae557604adf67be50417f59c2c2f167def9a775"
SHA256 = "fdf756fa7fcbe7404d5c60e26bff1a0c8b8aa1f72ced49e7dd0210fe288fb7fe"


if __name__ == "__main__":
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
    from huggingface_hub import snapshot_download

    snapshot_download("Qwen/Qwen2.5-0.5B-Instruct", local_dir=MODEL_PATH, revision=REVISION,
                      allow_patterns=["*.json", "*.safetensors", "LICENSE", "merges.txt"])
    with (MODEL_PATH / "model.safetensors").open("rb") as weights:
        if hashlib.file_digest(weights, "sha256").hexdigest() != SHA256:
            raise SystemExit("Checksum Qwen tidak cocok. Periksa ulang unduhan.")
    print("Qwen siap digunakan secara lokal.")

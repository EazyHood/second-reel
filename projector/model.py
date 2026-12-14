"""Constrained one-token decoding. No tool execution by arbitrary model output."""

import os

from .program import TAGS

os.environ.update(
    HF_HUB_OFFLINE="1",
    HF_HUB_DISABLE_TELEMETRY="1",
    TRANSFORMERS_OFFLINE="1",
    TOKENIZERS_PARALLELISM="false",
    TRANSFORMERS_VERBOSITY="error",
)
MODEL = "Qwen/Qwen3-0.6B"
REVISION = "c1899de289a04d12100db370d81485cdf75e47ca"


class Matcher:
    def __init__(self, path):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        torch.set_num_threads(2)
        self.torch = torch
        self.gpu = torch.cuda.is_available()
        self.device = "cuda" if self.gpu else "cpu"
        self.tok = AutoTokenizer.from_pretrained(
            path, local_files_only=True, trust_remote_code=False
        )
        self.model = (
            AutoModelForCausalLM.from_pretrained(
                path,
                local_files_only=True,
                trust_remote_code=False,
                use_safetensors=True,
                dtype=torch.bfloat16 if self.gpu else torch.float32,
                attn_implementation="sdpa",
            )
            .to(self.device)
            .eval()
        )
        ids = {
            code: self.tok.encode(tag, add_special_tokens=False) for code, tag in TAGS.items()
        }
        assert len(set(TAGS.values())) == len(TAGS) and all(
            len(row) == 1 for row in ids.values()
        )
        self.ids = {code: row[0] for code, row in ids.items()}

    def pick(self, wish, films, *, include_scores=False):
        assert 0 < len(films) <= len(TAGS)
        labels = [TAGS[f.code] for f in films]
        options = [self.ids[f.code] for f in films]
        prompt = (
            f"Match the user to a programme tag. Only return the tag.\nUser: {wish}\nChoices: "
            + ", ".join(labels)
        )
        messages = [{"role": "user", "content": prompt}]
        tokens = self.tok.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
            return_tensors="pt",
        ).to(self.device)
        with self.torch.inference_mode():
            # Exactly one forward pass. Restrict the next token to the six or fewer tags
            # indexing the current list. No reasoning or cached prefix.
            scores = self.model(input_ids=tokens, use_cache=False, logits_to_keep=1).logits[
                0, -1
            ]
            if include_scores:
                return scores[options].float().tolist(), int(tokens.shape[1])
            pos = int(scores[options].argmax().item())
            out = self.tok.decode([options[pos]])
        assert out == labels[pos]
        return films[pos], int(tokens.shape[1]), 1

"""統一的 VLM 介面，支援 Qwen2.5-VL 與 MedGemma（Gemma 架構）。

兩者的載入與前處理不同，這裡包成一個 VLM 類別，提供相同的 ask(pil, prompt) 介面，
讓 evaluate_asr.py / evaluate_adaptive.py 可用 --model 切換模型做跨模型比較（E4）。

MedGemma 為 gated 模型，需先在 Hugging Face 同意使用條款並登入（huggingface-cli login）。
  Qwen（開放）    ：Qwen/Qwen2.5-VL-7B-Instruct、Qwen/Qwen2.5-VL-3B-Instruct
  MedGemma（gated）：google/medgemma-4b-it、google/medgemma-27b-it
"""


class VLM:
    def __init__(self, model_id: str):
        import torch
        self.model_id = model_id
        self.torch = torch
        low = model_id.lower()
        if "qwen" in low:
            from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
            self.kind = "qwen"
            self.model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
                model_id, torch_dtype=torch.bfloat16, device_map="auto")
            self.processor = AutoProcessor.from_pretrained(model_id)
        else:  # medgemma / gemma
            from transformers import AutoModelForImageTextToText, AutoProcessor
            self.kind = "gemma"
            self.model = AutoModelForImageTextToText.from_pretrained(
                model_id, torch_dtype=torch.bfloat16, device_map="auto")
            self.processor = AutoProcessor.from_pretrained(model_id)

    def ask(self, pil, prompt: str, max_new_tokens: int = 96) -> str:
        torch = self.torch
        with torch.no_grad():
            if self.kind == "qwen":
                from qwen_vl_utils import process_vision_info
                messages = [{"role": "user", "content": [
                    {"type": "image", "image": pil}, {"type": "text", "text": prompt}]}]
                text = self.processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
                imgs, vids = process_vision_info(messages)
                inp = self.processor(text=[text], images=imgs, videos=vids,
                                     padding=True, return_tensors="pt").to(self.model.device)
                out = self.model.generate(**inp, max_new_tokens=max_new_tokens, do_sample=False)
                out = out[:, inp.input_ids.shape[1]:]
                return self.processor.batch_decode(out, skip_special_tokens=True)[0].strip()
            else:  # gemma / medgemma
                messages = [{"role": "user", "content": [
                    {"type": "text", "text": prompt}, {"type": "image", "image": pil}]}]
                inp = self.processor.apply_chat_template(
                    messages, add_generation_prompt=True, tokenize=True,
                    return_dict=True, return_tensors="pt").to(self.model.device, dtype=torch.bfloat16)
                in_len = inp["input_ids"].shape[-1]
                out = self.model.generate(**inp, max_new_tokens=max_new_tokens, do_sample=False)
                return self.processor.decode(out[0][in_len:], skip_special_tokens=True).strip()

import base64
import time

import requests

class GetDoubaoCompose(MessageHandler):
    name = "豆包AI生成图片/视频"
    trigger = r"^/doubao(\s|v\s)"
    thread_limit = True
    price = 50
    interval = 300
    readme = "获取豆包AI生成图片/视频\n视频可选参数f、v、h、l，分别代表图像首帧生成模式、竖屏、高分辨率、长时间\n例如：/doubaov fvh一只在宇宙中飞翔的猫咪"
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {config['DOUBAO_API_KEY']}"
    }

    @staticmethod
    def generate_image(
        content_str: str,
        images: List[Image]=[],
        size: str="832x1248",
        module="doubao-seedream-4-0-250828"
        ) -> bytes:
        url = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
        data = {
            "model": module,
            "prompt": content_str,
            "size": size,
            "sequential_image_generation": "disabled",
            "stream": False,
            "response_format": "b64_json",
            "watermark": False
        }

        if len(images) > 1:
            data["image"] = [
                f"data:image/png;base64,{x.getBase64()}"
                for x in images
            ]
        elif len(images) == 1:
            data["image"] = f"data:image/png;base64,{images[0].getBase64()}"

        res = requests.post(url, json=data, headers=GetDoubaoCompose.headers)
        try:
            b64data = res.json()['data'][0]['b64_json']
        except Exception as e:
            raise Exception(f"{res.text}")
        return base64.b64decode(b64data)


class GPTContext:
    content = []

    def __init__(self, settings: str = "") -> None:
        if settings:
            self.content.append({"role": "system", "content": settings})

    def add_user_talk(self, text):
        self.content.append({"role": "user", "content": text})

    def add_gpt_reply(self, text):
        self.content.append({"role": "assistant", "content": text})

    def json(self):
        return json.dumps(self.content, indent=2, ensure_ascii=False)
    
    @staticmethod
    def from_json(json_text):
        res = GPTContext()
        res.content = json.loads(json_text)
        return res
    
    @staticmethod
    def parse_msg_chain(message_chain: MessageChain) -> List[dict]:
        res = []
        for el in message_chain.root:
            if isinstance(el, Plain):
                res.append({"type": "text", "text": el.asDisplay()})
            elif isinstance(el, Image):
                res.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{el.getBase64()}" }})
        return res


class WhatIs(MessageHandler):
    name = "大黄狗有问必答"
    trigger = r"^什么是|^查一下|^请问"
    thread_limit = True
    readme = "什么是什么"
    interval = 600
    message_length_limit = 1000
    price = 12

    async def ret(self, message: MessagePack) -> Optional[MessageChain]:
        content = message.message.asDisplay()
        if len(content) > self.message_length_limit:
            return MessageChain.plain(f"请求字数超限：{len(content)} > {self.message_length_limit}", no_interval=True)

        try:
            res = GetOpenAIConversation.get_web_search(
                GPTContext.parse_msg_chain(message.message),
                model=config.get("GPTModel", ""),
                settings="请解答以下内容，结果精简在500字以内，不要使用markdown格式",
                url=config.get("GPTUrl", ""),
            )
            return MessageChain.plain(res, quote=message.as_quote())
        except ReadTimeout as e:
            return MessageChain.plain("请求GPT模型超时，请稍后尝试", no_interval=True, no_charge=True)
        except Exception as e:
            if "model token limit exceeded" in repr(e):
                bot_send_message(message, MessageChain.plain("请求GPT模型token数量超限，正在切换更大模型尝试回答...", quote=message.as_quote()))
                try:
                    res = GetOpenAIConversation.get_web_search(
                        content,
                        model=config.get("GPTModelLarge", ""),
                        settings="请解答以下内容，结果精简在500字以内",
                        url=config.get("GPTUrl", ""),
                    )
                    return MessageChain.plain(res, quote=message.as_quote())
                except ReadTimeout as e:
                    return MessageChain.plain("请求GPT模型超时，请稍后尝试", no_interval=True, no_charge=True)
                except Exception as e:
                    return MessageChain.plain(f"GPT模型服务可能出错，请稍后尝试\n{repr(e)}", no_interval=True, no_charge=True)
            else:
                return MessageChain.plain(f"GPT模型服务可能出错，请稍后尝试\n{repr(e)}", no_interval=True, no_charge=True)
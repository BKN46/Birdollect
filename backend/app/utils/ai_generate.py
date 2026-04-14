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

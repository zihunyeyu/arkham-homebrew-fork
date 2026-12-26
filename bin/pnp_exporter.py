"""
PNP (Print and Play) PDF导出模块

该模块负责将内容包中的卡牌导出为可打印的PDF文件，支持两种导出模式：
1. 单卡模式：一张卡一页，按正反面顺序排列
2. 打印纸模式：按指定纸张规格排版，带切割辅助线
"""

import errno
import json
import os
import re
import shutil
import tempfile
from typing import Dict, Any, List, Tuple, Optional
from datetime import datetime

from PIL import Image, ImageDraw
from reportlab.lib.pagesizes import A4, A3, letter
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from ExportHelper import ExportHelper


class PNPExporter:
    """PNP PDF导出器"""

    # 纸张规格定义 (宽, 高) 单位:mm
    PAPER_SIZES = {
        'A4': (210, 297),
        'A3': (297, 420),
        'Letter': (215.9, 279.4),
    }

    def __init__(self, export_params: Dict[str, Any], workspace_manager, task_id: Optional[str] = None,
                 log_callback=None, card_reader=None):
        """
        初始化PNP导出器

        Args:
            export_params: 导出参数，将传递给ExportHelper
            workspace_manager: 工作空间管理器
            task_id: 任务ID，用于实时日志更新
            log_callback: 日志回调函数，用于实时更新日志
        """
        self.export_params = export_params
        self.workspace_manager = workspace_manager
        self.logs = []
        self.task_id = task_id
        self.log_callback = log_callback
        self.card_reader = card_reader or self._read_card_json

        # 创建ExportHelper实例
        self.export_helper = ExportHelper(export_params, workspace_manager)

        # 遭遇组模式: 'classic' (经典模式-独立编号) 或 'range' (范围模式-复制图片)
        self.encounter_group_mode = export_params.get('encounter_group_mode', 'range')

    def _add_log(self, message: str) -> None:
        """添加日志"""
        self.logs.append(message)
        print(f"[PNPExporter] {message}")

        # 如果有日志回调函数，调用它来更新全局日志
        if self.log_callback:
            try:
                self.log_callback(message)
            except Exception as e:
                # 忽略日志更新错误，避免影响主流程
                print(f"[PNPExporter] 日志回调失败: {e}")

    def _extract_card_number(self, card_number_str: str) -> int:
        """
        从卡牌编号字符串中提取数字

        Args:
            card_number_str: 卡牌编号字符串

        Returns:
            提取的数字，如果提取失败则返回1
        """
        if not card_number_str:
            return 1

        # 使用正则提取数字
        match = re.search(r'\d+', str(card_number_str))
        if match:
            return int(match.group())
        return 1

    def _parse_encounter_group_number(self, encounter_group_number: str) -> Optional[int]:
        """
        从遭遇组编号字符串中解析起始编号

        Args:
            encounter_group_number: 遭遇组编号字符串，例如 "11-13/20" 或 "5/20"

        Returns:
            起始编号，如果解析失败则返回None

        示例:
            "11-13/20" -> 11
            "5/20" -> 5
            "invalid" -> None
        """
        if not encounter_group_number or not isinstance(encounter_group_number, str):
            return None

        try:
            # 尝试解析格式: "11-13/20" 或 "5/20"
            # 首先按 '/' 分割，获取左半部分
            parts = encounter_group_number.split('/')
            if not parts or len(parts) < 2:
                return None

            left_part = parts[0].strip()

            # 检查是否包含范围 (例如 "11-13")
            if '-' in left_part:
                # 取范围的第一个数字
                range_parts = left_part.split('-')
                if range_parts:
                    start_num_str = range_parts[0].strip()
                    # 提取数字
                    match = re.search(r'\d+', start_num_str)
                    if match:
                        return int(match.group())
            else:
                # 单个数字 (例如 "5")
                match = re.search(r'\d+', left_part)
                if match:
                    return int(match.group())

        except (ValueError, IndexError) as e:
            self._add_log(f"解析遭遇组编号失败: {encounter_group_number}, 错误: {e}")

        return None

    def _create_temp_directory(self) -> str:
        """
        在工作目录的.cache中创建临时文件夹

        Returns:
            临时文件夹的绝对路径
        """
        cache_dir = self.workspace_manager._get_absolute_path('.cache')
        os.makedirs(cache_dir, exist_ok=True)

        # 创建唯一的临时目录
        temp_dir = tempfile.mkdtemp(dir=cache_dir, prefix="pnp_export_")

        self._add_log(f"创建临时目录: {temp_dir}")
        return temp_dir

    def _export_card_images(
            self,
            cards: List[Dict[str, Any]],
            temp_dir: str,
            skip_default_back: bool = False,
            use_vector_text: bool = False
    ) -> List[Dict[str, Any]]:
        """
        导出所有卡牌图片到临时目录

        Args:
            cards: 卡牌列表
            temp_dir: 临时目录路径
            skip_default_back: 是否跳过默认静态卡背（仅图片导出模式使用）

        Returns:
            导出结果列表，每项包含卡牌信息和导出的图片路径
        """
        exported_cards = []
        card_export_index = 0  # 用于生成唯一的文件名索引

        for i, card_meta in enumerate(cards):
            try:
                card_filename = card_meta.get('filename', '')
                if not card_filename:
                    raise ValueError(f"第 {i + 1} 项缺少文件名")
                card_data = self.card_reader(card_filename)
                if not card_data:
                    copies = (card_meta.get('layout') or {}).get('quantity', 1)
                    raise ValueError(f"无法读取 {card_filename}（{copies} 份）")

                card_name = card_data.get('name', f'Card_{i + 1}')
                card_number = card_data.get('card_number', '')
                quantity = int(card_data.get('quantity') or 1)
                if not 1 <= quantity <= 999:
                    raise ValueError(f'{card_filename} 份数应为 1–999')
                encounter_group_number = card_data.get('encounter_group_number', '')

                self._add_log(f"正在导出卡牌: {card_name} (编号: {card_number}, 数量: {quantity})")

                # 检查是否使用经典模式且有遭遇组编号
                use_classic_mode = False
                start_encounter_num = None

                if self.encounter_group_mode == 'classic' and encounter_group_number:
                    start_encounter_num = self._parse_encounter_group_number(encounter_group_number)
                    if start_encounter_num is not None:
                        use_classic_mode = True
                        self._add_log(f"  → 使用经典模式，起始遭遇组编号: {start_encounter_num}")

                if use_classic_mode and start_encounter_num is not None:
                    # 经典模式：为每张卡生成独立的遭遇组编号
                    # 提取总数（例如从 "11-13/20" 中提取 "20"）
                    total_in_group = None
                    if '/' in encounter_group_number:
                        try:
                            total_str = encounter_group_number.split('/')[1].strip()
                            total_match = re.search(r'\d+', total_str)
                            if total_match:
                                total_in_group = int(total_match.group())
                        except Exception:
                            pass

                    # 为每个quantity生成独立的卡牌
                    for copy_idx in range(quantity):
                        # 克隆卡牌数据以避免修改原数据
                        card_data_copy = card_data.copy()

                        # 计算当前卡牌的遭遇组编号
                        current_encounter_num = start_encounter_num + copy_idx

                        # 生成新的遭遇组编号字符串
                        if total_in_group:
                            new_encounter_group_number = f"{current_encounter_num}/{total_in_group}"
                        else:
                            # 如果无法解析总数，使用原有格式
                            new_encounter_group_number = f"{current_encounter_num}"

                        card_data_copy['encounter_group_number'] = new_encounter_group_number
                        if card_data.get('back'):
                            card_data_copy['back'] = {**card_data['back'], 'encounter_group_number': new_encounter_group_number}

                        self._add_log(
                            f"  → 生成第 {copy_idx + 1}/{quantity} 张，遭遇组编号: {new_encounter_group_number}")

                        # 导出这张独立编号的卡牌
                        result = self._export_single_card_with_data(
                            card_filename, card_data_copy, card_name,
                            card_export_index, temp_dir,
                            skip_default_back=skip_default_back,
                            use_vector_text=use_vector_text
                        )

                        exported_cards.append(result)
                        card_export_index += 1

                else:
                    result = self._export_single_card_with_data(
                        card_filename, card_data, card_name,
                        card_export_index, temp_dir,
                        skip_default_back=skip_default_back,
                        use_vector_text=use_vector_text
                    )
                    result['card_meta'] = card_meta
                    result['quantity'] = quantity
                    exported_cards.append(result)
                    card_export_index += 1
            except Exception as e:
                raise ValueError(f"导出第 {i + 1} 项失败：{e}") from e

        return exported_cards

    def _read_card_json(self, card_filename: str) -> Optional[Dict[str, Any]]:
        """读取卡牌JSON数据"""
        try:
            card_content = self.workspace_manager.get_file_content(card_filename)
            if not card_content:
                return None
            return json.loads(card_content)
        except Exception as e:
            self._add_log(f"读取卡牌JSON失败 {card_filename}: {e}")
            return None

    def _export_single_card_with_data(
            self,
            card_filename: str,
            card_data: Dict[str, Any],
            card_name: str,
            index: int,
            temp_dir: str,
            skip_default_back: bool = False,
            use_vector_text: bool = False
    ) -> Dict[str, Any]:
        """经典编号和范围编号使用相同的正背面完整性校验。"""
        from bin.incremental_export import has_custom_back

        require_back = card_data.get('version') == '2.0' and (
            not skip_default_back or has_custom_back(card_data)
        )
        kwargs = {'skip_default_back': skip_default_back}
        if use_vector_text:
            kwargs['return_vector_text'] = True
        result = self.export_helper.export_card_auto(card_filename, card_data, **kwargs)
        if not isinstance(result, dict):
            result = {'front': result}
        elif 'image' in result:
            result = {'front': result['image'], 'front_vector_text': result.get('vector_text')}

        front_image = result.get('front')
        back_image = result.get('back')
        if not isinstance(front_image, Image.Image):
            raise ValueError(f"{card_filename} 缺少正面图片")
        if require_back and not isinstance(back_image, Image.Image):
            raise ValueError(f"{card_filename} 缺少背面图片")
        front_path, back_path = self._save_card_images(
            front_image, back_image, card_name, index, temp_dir
        )
        return {
            'card_meta': {'filename': card_filename},
            'card_data': card_data,
            'card_name': card_name,
            'card_number': card_data.get('card_number', ''),
            'quantity': 1,
            'front_path': front_path,
            'back_path': back_path,
            'front_vector_text': result.get('front_vector_text'),
            'back_vector_text': result.get('back_vector_text'),
            'is_landscape': front_image.width > front_image.height,
            'is_double_sided': back_path is not None
        }

    def _save_card_images(
            self,
            front_image: Image.Image,
            back_image: Optional[Image.Image],
            card_name: str,
            index: int,
            temp_dir: str
    ) -> Tuple[str, Optional[str]]:
        """
        保存卡牌图片，如果是横向卡牌则旋转

        Args:
            front_image: 正面图片
            back_image: 背面图片（跳过默认卡背时为 None）
            card_name: 卡牌名称
            index: 卡牌索引
            temp_dir: 临时目录

        Returns:
            (正面图片路径, 背面图片路径或None)
        """
        # 检查是否为横向卡牌
        is_landscape = front_image.width > front_image.height

        if is_landscape:
            # 横向卡牌：正面逆时针旋转90度，背面顺时针旋转90度
            front_image = front_image.rotate(90, expand=True)
            if back_image is not None:
                back_image = back_image.rotate(-90, expand=True)
            self._add_log(f"卡牌 {card_name} 为横向，已旋转")

        # 生成文件名（使用索引确保唯一性和排序）
        safe_name = "".join(c for c in card_name if c.isalnum() or c in (' ', '-', '_')).strip()
        front_filename = f"{index:04d}_{safe_name}_front.png"
        front_path = os.path.join(temp_dir, front_filename)
        front_image.save(front_path, 'PNG')

        back_path: Optional[str] = None
        if back_image is not None:
            back_filename = f"{index:04d}_{safe_name}_back.png"
            back_path = os.path.join(temp_dir, back_filename)
            back_image.save(back_path, 'PNG')

        return front_path, back_path

    def _sort_cards_by_number(self, exported_cards: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        按card_number排序卡牌

        Args:
            exported_cards: 导出的卡牌列表

        Returns:
            排序后的卡牌列表
        """
        return sorted(
            exported_cards,
            key=lambda x: self._extract_card_number(x['card_number'])
        )

    def _generate_single_card_pdf(
            self,
            exported_cards: List[Dict[str, Any]],
            output_path: str
    ) -> None:
        """
        生成单卡模式PDF（一张卡一页，按正反面顺序）

        Args:
            exported_cards: 导出的卡牌列表
            output_path: PDF输出路径
        """
        self._add_log("生成单卡模式PDF...")

        # 创建PDF
        c = canvas.Canvas(output_path)

        for card_info in exported_cards:
            quantity = card_info.get('quantity', 1)
            if quantity is None:
                quantity = 1

            front_path = card_info['front_path']
            back_path = card_info['back_path']

            # 根据quantity生成对应数量的副本
            for copy_num in range(quantity):
                # 读取图片获取尺寸
                from PIL import Image as PILImage
                with PILImage.open(front_path) as front_img:
                    width_px, height_px = front_img.size

                # 转换为mm（假设DPI为300）
                dpi = self.export_params.get('dpi', 300)
                width_mm = (width_px / dpi) * 25.4
                height_mm = (height_px / dpi) * 25.4

                # 设置页面大小为卡牌实际尺寸
                c.setPageSize((width_mm * mm, height_mm * mm))

                from bin.pdf_vector_text import draw_vector_text_on_canvas
                is_landscape = bool(card_info.get('is_landscape', False))

                # 添加正面（底图 + 矢量文字层）
                c.drawImage(front_path, 0, 0, width=width_mm * mm, height=height_mm * mm)
                draw_vector_text_on_canvas(
                    c, card_info.get('front_vector_text'),
                    0, 0, width_mm * mm, height_mm * mm,
                    rotation_deg=90 if is_landscape else 0
                )
                c.showPage()

                if back_path is None:
                    continue

                # 添加背面（底图 + 矢量文字层）
                c.drawImage(back_path, 0, 0, width=width_mm * mm, height=height_mm * mm)
                draw_vector_text_on_canvas(
                    c, card_info.get('back_vector_text'),
                    0, 0, width_mm * mm, height_mm * mm,
                    rotation_deg=-90 if is_landscape else 0
                )
                c.showPage()

        c.save()

    def _generate_print_sheet_pdf(
            self,
            exported_cards: List[Dict[str, Any]],
            output_path: str,
            paper_size: str = 'A4'
    ) -> None:
        """
        生成打印纸模式PDF（按纸张规格排版，带切割辅助线）

        Args:
            exported_cards: 导出的卡牌列表
            output_path: PDF输出路径
            paper_size: 纸张规格，默认A4
        """
        self._add_log(f"生成打印纸模式PDF (纸张: {paper_size})...")

        # 获取纸张尺寸
        if paper_size not in self.PAPER_SIZES:
            raise ValueError(f"不支持的纸张规格: {paper_size}")

        paper_width_mm, paper_height_mm = self.PAPER_SIZES[paper_size]

        # 读取第一张卡牌获取卡牌尺寸
        if not exported_cards:
            raise ValueError("没有卡牌可以导出")

        first_card = exported_cards[0]
        from PIL import Image as PILImage
        with PILImage.open(first_card['front_path']) as card_img:
            card_width_px, card_height_px = card_img.size

        # 转换为mm
        dpi = self.export_params.get('dpi', 300)
        card_width_mm = (card_width_px / dpi) * 25.4
        card_height_mm = (card_height_px / dpi) * 25.4

        # 计算每页可以放置多少张卡牌（无间隙）
        margin_mm = 5  # 边距
        card_gap_mm = 0  # 卡牌间距设为0

        cards_per_row = int((paper_width_mm - 2 * margin_mm) / card_width_mm)
        cards_per_col = int((paper_height_mm - 2 * margin_mm) / card_height_mm)
        cards_per_page = cards_per_row * cards_per_col

        if cards_per_page == 0:
            raise ValueError(
                f"卡牌尺寸 ({card_width_mm}x{card_height_mm}mm) 超过纸张尺寸 ({paper_width_mm}x{paper_height_mm}mm)")

        self._add_log(f"每页可放置: {cards_per_row}x{cards_per_col} = {cards_per_page} 张卡牌")

        # 创建PDF
        c = canvas.Canvas(output_path, pagesize=(paper_width_mm * mm, paper_height_mm * mm))

        # 准备卡牌列表（扩展quantity）
        all_cards = []
        for card_info in exported_cards:
            quantity = card_info.get('quantity', 1)
            if quantity is None:
                quantity = 1
            for _ in range(quantity):
                all_cards.append(card_info)

        # 分页处理
        total_cards = len(all_cards)
        total_pages = (total_cards + cards_per_page - 1) // cards_per_page * 2  # *2因为正反面

        self._add_log(f"总共 {total_cards} 张卡牌，需要 {total_pages} 页（正反面）")

        # 生成正面页和背面页
        for page_num in range(0, total_pages, 2):
            front_page_num = page_num // 2
            start_idx = front_page_num * cards_per_page
            end_idx = min(start_idx + cards_per_page, total_cards)
            page_cards = all_cards[start_idx:end_idx]

            # 正面页
            self._draw_card_page(
                c, page_cards, 'front',
                cards_per_row, cards_per_col,
                card_width_mm, card_height_mm,
                paper_width_mm, paper_height_mm,
                margin_mm, card_gap_mm
            )
            c.showPage()

            # 背面页（水平轴对应）
            self._draw_card_page(
                c, page_cards, 'back',
                cards_per_row, cards_per_col,
                card_width_mm, card_height_mm,
                paper_width_mm, paper_height_mm,
                margin_mm, card_gap_mm,
                mirror=True
            )
            c.showPage()

        c.save()

    def _export_pdf(self, exported_cards, output_path: str, mode: str, paper_size: str) -> str:
        """在目标文件系统内完成渲染，再独占发布完整 PDF。"""
        stem, extension = os.path.splitext(output_path)
        directory = os.path.dirname(output_path) or '.'
        with tempfile.TemporaryDirectory(dir=directory, prefix='.pnp-') as staging:
            staged_pdf = os.path.join(staging, 'render.pdf')
            if mode == 'single_card':
                self._generate_single_card_pdf(exported_cards, staged_pdf)
            elif mode == 'print_sheet':
                self._generate_print_sheet_pdf(exported_cards, staged_pdf, paper_size)
            else:
                raise ValueError(f"不支持的导出模式: {mode}")

            # 硬链接在目标已存在时失败，并发任务可安全尝试下一个名称。
            candidate = output_path
            index = 1
            while True:
                try:
                    self._publish_pdf(staged_pdf, candidate)
                    return candidate
                except FileExistsError:
                    index += 1
                    candidate = f"{stem}_{index}{extension}"

    @staticmethod
    def _publish_pdf(source: str, destination: str) -> None:
        try:
            os.link(source, destination)
            return
        except OSError as error:
            if error.errno not in (
                errno.EPERM, errno.EACCES, errno.ENOSYS, errno.EOPNOTSUPP, errno.EINVAL, errno.EXDEV
            ):
                raise

        # 不支持硬链接的文件系统仍须独占创建，写入失败只清理本次创建的文件。
        with open(source, 'rb') as src:
            dst = open(destination, 'xb')
            try:
                with dst:
                    shutil.copyfileobj(src, dst)
            except Exception:
                os.remove(destination)
                raise

    def _draw_card_page(
            self,
            c: canvas.Canvas,
            cards: List[Dict[str, Any]],
            side: str,
            cards_per_row: int,
            cards_per_col: int,
            card_width_mm: float,
            card_height_mm: float,
            paper_width_mm: float,
            paper_height_mm: float,
            margin_mm: float,
            card_gap_mm: float,
            mirror: bool = False
    ) -> None:
        """
        绘制一页卡牌

        Args:
            c: PDF Canvas对象
            cards: 本页的卡牌列表
            side: 'front' 或 'back'
            cards_per_row: 每行卡牌数
            cards_per_col: 每列卡牌数
            card_width_mm: 卡牌宽度(mm) - 包含出血
            card_height_mm: 卡牌高度(mm) - 包含出血
            paper_width_mm: 纸张宽度(mm)
            paper_height_mm: 纸张高度(mm)
            margin_mm: 边距(mm)
            card_gap_mm: 卡牌间距(mm)
            mirror: 是否水平镜像（用于背面）
        """
        # 获取出血尺寸
        bleed_mm = self.export_helper.bleed.value

        # 计算本页实际卡牌的行列数
        actual_cards = len(cards)
        actual_rows = (actual_cards + cards_per_row - 1) // cards_per_row
        actual_cols = min(actual_cards, cards_per_row)

        # 计算实际使用的总宽度和总高度
        total_content_width = actual_cols * card_width_mm + (actual_cols - 1) * card_gap_mm
        total_content_height = actual_rows * card_height_mm + (actual_rows - 1) * card_gap_mm

        # 计算起始偏移量，使内容居中
        start_x = (paper_width_mm - total_content_width) / 2
        start_y = (paper_height_mm - total_content_height) / 2

        for idx, card_info in enumerate(cards):
            row = idx // cards_per_row
            col = idx % cards_per_row

            # 如果是背面且需要镜像，则水平翻转列号
            if mirror:
                col = actual_cols - 1 - col

            # 计算卡牌位置（居中排列）
            x = start_x + col * (card_width_mm + card_gap_mm)
            # 注意：PDF坐标系是左下角为原点，所以y坐标需要从下往上计算
            y = paper_height_mm - start_y - (row + 1) * card_height_mm - row * card_gap_mm

            # 获取图片路径
            image_path = card_info['front_path'] if side == 'front' else card_info['back_path']
            if image_path is None:
                # 单面卡在背面页保留对应空位，后续卡牌仍按原列号镜像。
                continue

            # 读取实际图片尺寸（像素）并转换为mm（按导出DPI）
            try:
                from PIL import Image as PILImage
                with PILImage.open(image_path) as im:
                    iw_px, ih_px = im.size
            except Exception:
                iw_px, ih_px = int(card_width_mm * self.export_helper.dpi / 25.4), int(card_height_mm * self.export_helper.dpi / 25.4)

            dpi = self.export_helper.dpi
            iw_mm = (iw_px / dpi) * 25.4
            ih_mm = (ih_px / dpi) * 25.4

            # 在单元格中居中绘制，不拉伸变形；保持正反面对准
            draw_x = x + (card_width_mm - iw_mm) / 2
            draw_y = y + (card_height_mm - ih_mm) / 2

            c.drawImage(image_path, draw_x * mm, draw_y * mm, width=iw_mm * mm, height=ih_mm * mm)

            from bin.pdf_vector_text import draw_vector_text_on_canvas
            vec_payload = card_info.get('front_vector_text') if side == 'front' else card_info.get('back_vector_text')
            is_landscape = bool(card_info.get('is_landscape', False))
            rotation_deg = (90 if side == 'front' else -90) if is_landscape else 0
            draw_vector_text_on_canvas(
                c, vec_payload,
                draw_x * mm, draw_y * mm, iw_mm * mm, ih_mm * mm,
                rotation_deg=rotation_deg
            )

            # 判断是否在边缘，只在边缘卡牌绘制外侧裁剪线（按实际卡牌尺寸绘制）
            is_left_edge = (col == 0)
            is_right_edge = (col == actual_cols - 1)
            is_top_edge = (row == 0)
            is_bottom_edge = (row == actual_rows - 1)

            # 绘制裁剪线（在出血线位置，基于实际卡牌尺寸）
            self._draw_cut_marks(
                c, draw_x, draw_y, iw_mm, ih_mm,
                bleed_mm,  # 传入出血尺寸
                draw_left=is_left_edge,
                draw_right=is_right_edge,
                draw_top=is_top_edge,
                draw_bottom=is_bottom_edge
            )

    def _draw_cut_marks(
            self,
            c: canvas.Canvas,
            x_mm: float,
            y_mm: float,
            width_mm: float,
            height_mm: float,
            bleed_mm: float,
            mark_length_mm: float = 8,  # 裁剪线长度
            draw_left: bool = True,
            draw_right: bool = True,
            draw_top: bool = True,
            draw_bottom: bool = True
    ) -> None:
        """
        绘制切割辅助线（完全在图片外部，标记出血线位置）

        Args:
            c: PDF Canvas对象
            x_mm: 卡牌（含出血）左下角x坐标(mm)
            y_mm: 卡牌（含出血）左下角y坐标(mm)
            width_mm: 卡牌宽度(mm)，含出血
            height_mm: 卡牌高度(mm)，含出血
            bleed_mm: 出血尺寸(mm)
            mark_length_mm: 辅助线长度(mm)
            draw_left: 是否绘制左侧裁剪线
            draw_right: 是否绘制右侧裁剪线
            draw_top: 是否绘制顶部裁剪线
            draw_bottom: 是否绘制底部裁剪线
        """
        c.setStrokeColorRGB(0.5, 0.5, 0.5)  # 灰色
        c.setLineWidth(0.25)

        # 计算出血线在图片内的位置（从图片边缘向内bleed_mm）
        # 但裁剪线要画在图片外面，对齐这些位置
        bleed_left_x = x_mm + bleed_mm  # 左侧出血线的x坐标
        bleed_right_x = x_mm + width_mm - bleed_mm  # 右侧出血线的x坐标
        bleed_bottom_y = y_mm + bleed_mm  # 底部出血线的y坐标
        bleed_top_y = y_mm + height_mm - bleed_mm  # 顶部出血线的y坐标

        # 图片的实际边界
        image_left = x_mm
        image_right = x_mm + width_mm
        image_bottom = y_mm
        image_top = y_mm + height_mm

        # 四个角的出血线位置
        corners = [
            (bleed_left_x, bleed_bottom_y, draw_left, draw_bottom, 'left', 'bottom'),  # 左下
            (bleed_right_x, bleed_bottom_y, draw_right, draw_bottom, 'right', 'bottom'),  # 右下
            (bleed_left_x, bleed_top_y, draw_left, draw_top, 'left', 'top'),  # 左上
            (bleed_right_x, bleed_top_y, draw_right, draw_top, 'right', 'top'),  # 右上
        ]

        for bleed_x, bleed_y, draw_h, draw_v, h_side, v_side in corners:
            # 绘制水平裁剪线（完全在图片外）
            if draw_h:
                if h_side == 'left':
                    # 左侧：从图片左边缘向外延伸
                    c.line(
                        (image_left - mark_length_mm) * mm, bleed_y * mm,
                        image_left * mm, bleed_y * mm
                    )
                else:  # right
                    # 右侧：从图片右边缘向外延伸
                    c.line(
                        image_right * mm, bleed_y * mm,
                        (image_right + mark_length_mm) * mm, bleed_y * mm
                    )

            # 绘制垂直裁剪线（完全在图片外）
            if draw_v:
                if v_side == 'bottom':
                    # 底部：从图片底边向外延伸
                    c.line(
                        bleed_x * mm, (image_bottom - mark_length_mm) * mm,
                        bleed_x * mm, image_bottom * mm
                    )
                else:  # top
                    # 顶部：从图片顶边向外延伸
                    c.line(
                        bleed_x * mm, image_top * mm,
                        bleed_x * mm, (image_top + mark_length_mm) * mm
                    )

    def _export_images_mode(
            self,
            exported_cards: List[Dict[str, Any]],
            output_path: str
    ) -> Tuple[str, int]:
        """复制已渲染的 PNG，每批使用独立目录，同号卡的全部副本共享一个后缀。"""
        self._add_log("使用图片导出模式...")
        content_pack_name = os.path.splitext(os.path.basename(output_path))[0] if output_path else "card_export"
        prefix = self.export_params.get('prefix', '')
        if re.search(r'[/\\:\x00-\x1f]', prefix):
            raise ValueError("图片文件名前缀不能包含路径分隔符、冒号或控制字符")
        if prefix:
            self._add_log(f"使用文件名前缀: {prefix}")

        export_dir = self._create_export_directory(content_pack_name)
        reserved = set()
        occurrences = {}
        written = []
        try:
            for card in exported_cards:
                quantity = card['quantity']
                number = card['card_number']
                key = (self._extract_card_number(number), quantity)
                occurrence = occurrences.get(key, 0) + 1
                # 编号和副本号都可能超过补零宽度，按完整文件名检查整组。
                while True:
                    fronts = {
                        self._generate_image_filename(prefix, number, n, 'front', quantity, occurrence)
                        for n in range(1, quantity + 1)
                    }
                    if reserved.isdisjoint(fronts):
                        break
                    occurrence += 1
                reserved.update(fronts)
                occurrences[key] = occurrence
                for copy_num in range(1, quantity + 1):
                    for side in ('front', 'back'):
                        source = card[f'{side}_path']
                        if source is None:
                            continue
                        filename = self._generate_image_filename(
                            prefix, number, copy_num, side, quantity, occurrence
                        )
                        destination = os.path.join(export_dir, filename)
                        with open(source, 'rb') as src, open(destination, 'xb') as dst:
                            written.append(destination)
                            shutil.copyfileobj(src, dst)
                    self._add_log(f"  ✓ 导出 {card['card_name']} 副本 {copy_num}/{quantity}")
        except Exception:
            for path in written:
                os.remove(path)
            if not os.listdir(export_dir):
                os.rmdir(export_dir)
            raise

        self._add_log(f"图片导出完成，共导出 {len(written)} 个文件到: {export_dir}")
        return export_dir, len(written)

    def _create_export_directory(self, content_pack_name: str) -> str:
        """
        在工作目录创建导出文件夹

        Args:
            content_pack_name: 内容包名称

        Returns:
            导出文件夹的绝对路径
        """
        # 生成文件夹名称: 内容包名称+日期
        date_str = datetime.now().strftime('%Y%m%d')
        folder_name = f"{content_pack_name}_{date_str}"

        # 独占创建目录，防止同日重复导出或并发任务覆盖其他文件。
        base_dir = self.workspace_manager._get_absolute_path(folder_name)
        export_dir = base_dir
        index = 1
        while True:
            try:
                os.mkdir(export_dir)
                break
            except FileExistsError:
                index += 1
                export_dir = f"{base_dir}_{index}"

        self._add_log(f"创建导出目录: {export_dir}")
        return export_dir

    def _generate_image_filename(
            self,
            prefix: str,
            card_number: str,
            copy_index: int,
            side: str,
            quantity: int,
            occurrence: int = 1
    ) -> str:
        """
        生成图片文件名

        Args:
            prefix: 用户输入的前缀
            card_number: 卡牌编号
            copy_index: 副本编号（从1开始）
            side: 'front' 或 'back'
            quantity: 卡牌数量
            occurrence: 本批同编号、同份数的卡牌序号

        Returns:
            文件名（不含路径）

        Examples:
            _generate_image_filename("MY_", "5", 1, "front", 3)
            => "MY_000501_front_3.png"
        """
        # 提取并补齐卡牌编号为4位
        card_num = self._extract_card_number(card_number)
        card_num_str = f"{card_num:04d}"

        # 补齐副本编号为2位
        copy_num_str = f"{copy_index:02d}"

        # 首次出现时保留旧文件名，冲突时在卡面标记前插入序号。
        suffix = f"_{occurrence}" if occurrence > 1 else ""
        filename = f"{prefix}{card_num_str}{copy_num_str}{suffix}_{side}_{quantity}.png"

        return filename

    def export_pnp(
            self,
            cards: List[Dict[str, Any]],
            output_path: str,
            mode: str = 'single_card',
            paper_size: str = 'A4'
    ) -> Dict[str, Any]:
        """
        导出PNP PDF或图片

        Args:
            cards: 内容包的卡牌列表
            output_path: 输出路径（PDF路径或用作内容包名称）
            mode: 导出模式，'single_card'、'print_sheet' 或 'images'
            paper_size: 纸张规格（仅在print_sheet模式下使用）

        Returns:
            导出结果
        """
        try:
            self.logs = []
            self._add_log(f"开始导出 (模式: {mode})...")
            self._add_log(f"总卡牌数: {len(cards)}")

            # 1. 创建临时目录
            temp_dir = self._create_temp_directory()

            try:
                # 2. 导出所有卡牌图片（仅图片导出模式跳过默认卡背；PDF模式启用矢量文字层）
                self._add_log("开始导出卡牌图片...")
                exported_cards = self._export_card_images(
                    cards, temp_dir,
                    skip_default_back=(mode == 'images'),
                    use_vector_text=(mode in ('single_card', 'print_sheet'))
                )

                if not exported_cards:
                    raise ValueError("没有成功导出任何卡牌图片")

                self._add_log(f"成功导出 {len(exported_cards)} 张卡牌图片")

                # 3. 按card_number排序
                exported_cards = self._sort_cards_by_number(exported_cards)
                self._add_log("卡牌已按编号排序")

                # 4. 根据模式生成输出
                if mode == 'images':
                    # 图片导出模式
                    output_dir, files_exported = self._export_images_mode(exported_cards, output_path)
                    return {
                        'success': True,
                        'mode': 'images',
                        'output_dir': output_dir,
                        'files_exported': files_exported,
                        'cards_exported': sum(c['quantity'] for c in exported_cards),
                        'logs': self.logs.copy()
                    }
                output_path = self._export_pdf(exported_cards, output_path, mode, paper_size)
                self._add_log(f"PDF导出成功: {output_path}")

                return {
                    'success': True,
                    'mode': mode,
                    'output_path': output_path,
                    'cards_exported': sum(c['quantity'] for c in exported_cards),
                    'logs': self.logs.copy()
                }

            finally:
                # 5. 清理临时目录
                try:
                    shutil.rmtree(temp_dir)
                    self._add_log(f"清理临时目录: {temp_dir}")
                except Exception as e:
                    self._add_log(f"清理临时目录失败: {e}")

        except Exception as e:
            self._add_log(f"导出失败: {e}")
            import traceback
            self._add_log(f"详细错误: {traceback.format_exc()}")
            return {
                'success': False,
                'error': str(e),
                'logs': self.logs.copy()
            }

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from ns.android.guide import prepare


HTML = """<!doctype html><html><body>
<nav><h4 class=chapter>站点入口</h4></nav>
<div class=elementor-widget-theme-post-content>
  <div class=elementor-accordion>
    <div class=elementor-accordion-item>
      <div class=elementor-tab-title>阅读须知</div>
      <div class=elementor-tab-content hidden><p>进入纸舟村前准备灯油。</p></div>
    </div>
    <div class=elementor-accordion-item>
      <div class=elementor-tab-title><a>第一章 山风来信</a></div>
      <div class=elementor-tab-content style="display: none">
        <h4 class=chapter>第一章 山风来信</h4>
        <p><div class=text-divider>第一天</div></p>
        <p>桥头<strong>向左</strong>，找邮差。<br>带上两封信。</p>
        <div class=hidden_quest_border>
          <h5 class=collapseomatic>秘密投递</h5>
          <div id=excerpt-letter class=collapseomatic_excerpt>奖励：<strong>蓝纸</strong></div>
          <div id=swapexcerpt-letter style="display:none">结算：两张纸</div>
          <div class=collapseomatic_content aria-hidden=true>
            <p>从钟楼的后门进入。</p>
            <details><summary>第二封信</summary><p>藏在深色抽屉里。</p></details>
            <table><caption>取信清单</caption>
              <tr><th>位置</th><th>物品</th></tr>
              <tr><td>顶楼</td><td>山蓝墨水</td></tr></table>
          </div>
          <div id=excerpt-map class=collapseomatic_excerpt>走西门</div>
          <div id=swapexcerpt-map style="display:none"><span>走西门</span></div>
        </div>
        <p>回村交差。</p>
        <p><div class=text-divider>翌日</div>
        <p>把空信封放回箱子。</p>
        <div hidden>隐藏浮层</div><div class=adsbygoogle>广告文案</div>
        <div id=privacy-policy>隐私说明</div>
        <script>脚本暗号</script><style>样式暗号</style>
        <p>咨询<a href="mailto:mock@example.invalid">私人地址</a>邮务柜台。</p>
      </div>
    </div>
  </div>
  <div class=elementor-widget-button>展开及关闭</div>
</div>
<footer>页脚联系信息</footer>
</body></html>"""


def document(content):
    return f"<main><h4 class=chapter>山风来信</h4>{content}</main>"


def read_rows(html):
    return json.loads(prepare.convert_html(html))["rows"]


class PrepareTest(unittest.TestCase):
    def test_real_shape_with_original_text(self):
        self.assertEqual(json.loads(prepare.convert_html(HTML)), {
            "schema": 1,
            "source": "https://trails-game.com/walkthrough/zero-kai-walkthrough/",
            "rows": [
                ["chapter", "前言"],
                ["heading", "阅读须知"],
                ["body", "进入纸舟村前准备灯油。"],
                ["chapter", "第一章 山风来信"],
                ["section", "第一天"],
                ["body", "桥头向左，找邮差。"],
                ["body", "带上两封信。"],
                ["heading", "秘密投递"],
                ["note", "奖励：蓝纸"],
                ["note", "结算：两张纸"],
                ["body", "从钟楼的后门进入。"],
                ["heading", "第二封信"],
                ["body", "藏在深色抽屉里。"],
                ["note", "取信清单"],
                ["table", "位置\t物品\n顶楼\t山蓝墨水"],
                ["note", "走西门"],
                ["body", "回村交差。"],
                ["section", "翌日"],
                ["body", "把空信封放回箱子。"],
                ["body", "咨询邮务柜台。"],
            ],
        })

    def test_images_in_order_and_filtered(self):
        rows = read_rows(document("""
            <p>见路牌。</p>
            <a href="//cdn.trails-game.com/wp-content/uploads/fir-map.png?utm_source=sample#path">
              <picture><source srcset="/wp-content/uploads/fir-small.webp 600w">
                <img alt="杉树林地图" src="./saved/fir-small.png" loading=lazy></picture>
            </a>
            <p>经过石桥。</p>
            <figure><img data-lazy-src="/wp-content/uploads/stone-chest.jpg" src="data:image/gif;base64,AA">
              <figcaption>石桥下面的箱子</figcaption></figure>
            <div class=collapseomatic_content hidden>
              <img alt="末站地图" data-srcset="/wp-content/uploads/end-small.webp 100w, /wp-content/uploads/end.webp 800w">
            </div>
            <a href="/walkthrough/elsewhere/">
              <picture><source srcset="/wp-content/uploads/ferry-map.webp 700w">
                <img alt="码头路径" src="data:image/gif;base64,AA"></picture>
            </a>
            <img src="/wp-content/uploads/station.png" alt="IMG0001.png">
            <img src="https://pixel.invalid/track.png" alt="外部图片说明">
            <img src="./saved/no-remote.png" alt="本地图片说明">
            <img src="/wp-content/uploads/fake.png" width=1 height=1 alt="像素">
            <img src="/wp-content/uploads/site-logo.png">
            <img class=site-icon src="/wp-content/uploads/link.png" alt="装饰">
            <nav><img src="/wp-content/uploads/navigation-map.png"></nav>
            <p>结束。</p>
        """))
        self.assertEqual(rows, [
            ["chapter", "山风来信"],
            ["body", "见路牌。"],
            {"kind": "image", "text": "杉树林地图", "url": "https://cdn.trails-game.com/wp-content/uploads/fir-map.png"},
            ["body", "经过石桥。"],
            {"kind": "image", "text": "石桥下面的箱子", "url": "https://trails-game.com/wp-content/uploads/stone-chest.jpg"},
            {"kind": "image", "text": "末站地图", "url": "https://trails-game.com/wp-content/uploads/end.webp"},
            {"kind": "image", "text": "码头路径", "url": "https://trails-game.com/wp-content/uploads/ferry-map.webp"},
            {"kind": "image", "text": "配图", "url": "https://trails-game.com/wp-content/uploads/station.png"},
            ["note", "外部图片说明"],
            ["note", "本地图片说明"],
            ["body", "结束。"],
        ])

    def test_table_spans_optional_end_tags_and_inline_breaks(self):
        rows = read_rows(document("""
            <table><tr><th rowspan=2>信筒<th colspan=2>班次
              <tr><th>上午<th>下午
              <tr><td>村口<td>满<br>加派<td>
              <tr><td>乡道<td>空<td>满</table>
        """))
        self.assertEqual(rows[1], ["table", "信筒\t班次\t\n\t上午\t下午\n村口\t满 / 加派\t\n乡道\t空\t满"])

    def test_tables_split_at_record_boundaries_and_keep_images_in_place(self):
        record = "𠮷" * 2047
        rows = read_rows(document(
            f'<table><tr><td>{record}<tr><td>次班<td>一人'
            '<img src="/wp-content/uploads/route.jpg"><tr><td>末班</table>'
        ))
        self.assertEqual(rows[1:], [
            ["table", record],
            ["table", "次班\t一人"],
            {"kind": "image", "text": "配图", "url": "https://trails-game.com/wp-content/uploads/route.jpg"},
            ["table", "末班"],
        ])

    def test_utf16_limits(self):
        maximum = "🪁" * (prepare.MAX_UNITS // 2)
        self.assertEqual(read_rows(document(f"<p>{maximum}</p>"))[1], ["body", maximum])
        with self.assertRaisesRegex(ValueError, "UTF-16"):
            read_rows(document(f"<p>{maximum}多</p>"))
        with self.assertRaisesRegex(ValueError, "table record"):
            read_rows(document(f"<table><tr><td>{maximum}<td>多</table>"))
        with self.assertRaisesRegex(ValueError, "UTF-16"):
            read_rows(document(f'<img src="/wp-content/uploads/square.jpg" alt="{maximum}多">'))

    def test_row_limit(self):
        body = "<p>纸</p>" * (prepare.MAX_ROWS - 1)
        self.assertEqual(len(read_rows(document(body))), prepare.MAX_ROWS)
        with self.assertRaisesRegex(ValueError, "12000 rows"):
            read_rows(document(body + "<p>舟</p>"))

    def test_utf8_file_limit(self):
        block = "<p>" + "森" * prepare.MAX_UNITS + "</p>"
        body = block * ((prepare.MAX_BYTES // (prepare.MAX_UNITS * 3 + 12)) - 1)
        body += "<p>边缘"
        current = len(prepare.convert_html(document(body + "</p>")))
        full_characters, remainder = divmod(prepare.MAX_BYTES - current, 3)
        maximum = body + "泉" * full_characters + "z" * remainder + "</p>"
        self.assertEqual(len(prepare.convert_html(document(maximum))), prepare.MAX_BYTES)
        with self.assertRaisesRegex(ValueError, "4 MiB"):
            read_rows(document(maximum[:-4] + "z</p>"))

    def test_only_matching_chapters_and_no_empty_result(self):
        for html in ("<nav><h4 class=chapter>菜单</h4></nav>", '<h4 class=chapter> </h4><p>正文</p>'):
            with self.subTest(html=html), self.assertRaisesRegex(ValueError, "chapters found"):
                read_rows(html)
        self.assertEqual(read_rows('<h4 class=chapter>前言</h4>'), [["chapter", "前言"]])

    def test_cli_read_write_and_preserve_previous_output_on_error(self):
        with tempfile.TemporaryDirectory(prefix="guide-prepare-test-") as directory:
            input_path = Path(directory, "local.html")
            output_path = Path(directory, "guide.json")
            input_path.write_text(HTML, encoding="utf-8-sig")
            command = [sys.executable, "-B", str(prepare.__file__), "--input", str(input_path), "--output"]
            result = subprocess.run([*command, str(output_path)], capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            output = output_path.read_bytes()
            self.assertEqual(output, prepare.convert_html(HTML))
            self.assertIn("纸舟村".encode(), output)
            rejected = subprocess.run([*command, str(input_path)], capture_output=True)
            self.assertEqual(rejected.returncode, 1)
            self.assertEqual(input_path.read_text(encoding="utf-8-sig"), HTML)
            input_path.write_bytes(b"\xff")
            rejected = subprocess.run([*command, str(output_path)], capture_output=True)
            self.assertEqual(rejected.returncode, 1)
            self.assertEqual(output_path.read_bytes(), output)
            self.assertEqual(set(Path(directory).iterdir()), {input_path, output_path})


if __name__ == "__main__":
    unittest.main()

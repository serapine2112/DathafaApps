from datetime import date
from io import BytesIO
from math import ceil

import xlwt


MONTHS = ("Januari", "Februari", "Maret", "April", "Mei", "Juni",
          "Juli", "Agustus", "September", "Oktober", "November", "Desember")
STATUS = {"healthy": "Sehat", "sick": "Sakit", "dead": "Mati"}
COUNTS = ("healthy", "sick", "dead", "total", "ever_sick")
ROWS_PER_SHEET = 65_000


def _styles(book):
    palette = ["115D4D", "FFFFFF", "1C3933", "536A64", "EDF6F2", "D5EFE4",
               "E4F6E9", "16734C", "FFF0D2", "865602", "FCE4DF", "9B3324"]
    for index, color in enumerate(palette, 32):
        book.set_colour_RGB(index, *bytes.fromhex(color))

    def style(bg, fg=34, *, bold=False, size=11, fmt="General", align="left"):
        cell = xlwt.XFStyle()
        cell.font.name = "Calibri"
        cell.font.height = size * 20
        cell.font.bold = bold
        cell.font.colour_index = fg
        cell.pattern.pattern = xlwt.Pattern.SOLID_PATTERN
        cell.pattern.pattern_fore_colour = bg
        cell.alignment.vert = xlwt.Alignment.VERT_CENTER
        cell.alignment.horz = {"left": xlwt.Alignment.HORZ_LEFT, "right": xlwt.Alignment.HORZ_RIGHT,
                               "center": xlwt.Alignment.HORZ_CENTER}[align]
        cell.alignment.wrap = 1
        cell.num_format_str = fmt
        return cell

    styles = {
        "title": style(32, 33, bold=True, size=15),
        "subtitle": style(37, 32, bold=True),
        "info": style(33, 35, size=10),
        "header": style(32, 33, bold=True, align="center"),
        "healthy": style(38, 39, bold=True, align="center"),
        "sick": style(40, 41, bold=True, align="center"),
        "dead": style(42, 43, bold=True, align="center"),
    }
    for key, bg in (("even", 33), ("odd", 36), ("total", 37)):
        styles[key] = {
            "text": style(bg, bold=key == "total", fmt="@"),
            "number": style(bg, bold=key == "total", fmt="#,##0", align="right"),
            "date": style(bg, align="center", fmt="dd/mm/yyyy"),
        }
    return styles


def _height(sheet, row, points):
    line = sheet.row(row)
    line.height_mismatch = True
    line.height = int(points * 20)


def _pages(book, title, subtitle, rows, columns, hints, styles):
    for start in range(0, max(1, len(rows)), ROWS_PER_SHEET):
        page_no = start // ROWS_PER_SHEET + 1
        name = title if page_no == 1 else f"{title} {page_no}"
        sheet = book.add_sheet(name)
        sheet.show_grid = False
        sheet.portrait = False
        sheet.fit_width_to_pages = 1
        sheet.fit_height_to_pages = 0
        for col, (_, width) in enumerate(columns):
            sheet.col(col).width = width * 256

        def banner(row, text, key, height):
            sheet.write_merge(row, row, 0, len(columns) - 1, text, styles[key])
            _height(sheet, row, height)

        banner(0, "DathafaApps   /   " + name, "title", 34)
        banner(1, subtitle, "subtitle", 32)
        for row, hint in enumerate(hints, 2):
            banner(row, hint, "info", 27)
        header = 2 + len(hints)
        for col, (label, _) in enumerate(columns):
            sheet.write(header, col, label, styles["header"])
        _height(sheet, header, 26)
        sheet.panes_frozen = True
        sheet.horz_split_pos = header + 1
        if not rows:
            banner(header + (2 if title == "Ringkasan" else 1),
                   "Belum ada data untuk periode dan kandang yang dipilih.", "info", 30)
        yield sheet, header + 1, rows[start:start + ROWS_PER_SHEET]


def _group_sheets(book, data, subtitle, styles):
    columns = [("Kandang", 24), ("Sehat", 14), ("Sakit", 14), ("Hidup", 14), ("Mati bulan ini", 21)]
    for sheet, row, entries in _pages(book, "Status ayam", subtitle, data["by_coop"], columns, [
            "Jumlah hidup pada akhir periode adalah jumlah sehat ditambah sakit. Kematian dilaporkan terpisah."
    ], styles):
        for i, pool in enumerate(entries):
            fmt = styles["odd" if i % 2 else "even"]
            sheet.write(row, 0, pool["coop"], fmt["text"])
            for col, n in enumerate([pool["healthy"], pool["sick"], pool["healthy"] + pool["sick"], pool["dead"]], 1):
                sheet.write(row, col, n, fmt["number"])
            _height(sheet, row, 30)
            row += 1
    columns = [("Tanggal catatan", 19), ("Kandang", 18), ("Sehat masuk", 16), ("Sakit baru", 14),
               ("Mati", 11), ("Dari sakit", 14), ("Sembuh", 13), ("ID catatan", 15), ("Kode kasus", 18),
               ("Catatan", 44), ("Pelapor", 26), ("Dikoreksi oleh", 26)]
    hints = ["Dari sakit merupakan bagian dari jumlah mati. Catatan individu lama menunjukkan status saja dan tidak dijumlah ulang."]
    for sheet, row, entries in _pages(book, "Riwayat", subtitle, data["history"], columns, hints, styles):
        for i, item in enumerate(entries):
            fmt = styles["odd" if i % 2 else "even"]
            sheet.write(row, 0, date.fromisoformat(item["date"]), fmt["date"])
            sheet.write(row, 1, item["coop"], fmt["text"])
            note = item.get("note") or ""
            if "counts" in item:
                for col, field in enumerate(("healthy", "sick", "dead", "dead_sick", "recovered"), 2):
                    sheet.write(row, col, item["counts"][field], fmt["number"])
            else:
                note = " · ".join(filter(None, ["Status lama", STATUS[item["status"]], note]))
            sheet.write(row, 7, item["id"], fmt["number"])
            reporter = item.get("reporter") or "Data lama"
            corrected = item.get("corrected_by") or ""
            for col, value in enumerate((item.get("case_id") or "", note, reporter, corrected), 8):
                sheet.write(row, col, str(value), fmt["text"])
            lines = sum(max(1, ceil(len(part) / 38)) for part in note.split("\n"))
            lines = max(lines, ceil(len(reporter) / 20), ceil(len(corrected) / 20))
            _height(sheet, row, min(400, max(32, 16 * lines + 6)))
            row += 1


def make_xls(data):
    book = xlwt.Workbook(encoding="utf-8")
    styles = _styles(book)
    year, month = data["month"].split("-")
    selected = "Kandang " + str(data["coop"]) if data["coop"] else "Semua kandang"
    today = date.fromisoformat(data["today"]).strftime("%d/%m/%Y")
    subtitle = f"{MONTHS[int(month) - 1]} {year}    •    {selected}    •    Diunduh {today}"
    columns = [("Kandang", 24), ("Sehat", 13), ("Sakit", 13), ("Mati", 13),
               ("Jumlah ayam", 17), ("Pernah sakit", 19)]
    hints = [
        "Setiap ayam dihitung sekali menurut status terakhir. Jumlah ayam mencakup sehat, sakit, dan mati pada bulan ini.",
        "Status hidup bulan lalu tetap dihitung sampai ada perubahan. Kematian dari bulan sebelumnya tidak dihitung lagi.",
        "Pernah sakit menghitung ayam unik dengan catatan sakit bulan ini, termasuk yang kemudian sembuh atau mati. Angka ini tidak ditambahkan ke jumlah ayam.",
    ]
    grouped = data.get("grouped") or not (data["history"] or data["birds"])
    if grouped:
        columns[-1] = ("Sakit baru", 19)
        hints = [
            "Jumlah ayam meliputi sehat, sakit dan yang mati bulan ini. Tanpa populasi awal, hanya jumlah yang dilaporkan yang diketahui.",
            "Ayam hidup diteruskan ke bulan berikutnya. Kematian hanya dihitung pada bulan kejadian.",
            "Sakit baru menghitung kejadian selama bulan pilihan, termasuk ayam yang kemudian sembuh atau mati.",
        ]
    for sheet, row, coops in _pages(book, "Ringkasan", subtitle, data["by_coop"], columns, hints, styles):
        for i, item in enumerate([data["totals"], *coops]):
            fmt = styles["total" if i == 0 else "even" if i % 2 else "odd"]
            sheet.write(row, 0, "Total pilihan" if not i else str(item["coop"]), fmt["text"])
            for col, key in enumerate(COUNTS, 1):
                sheet.write(row, col, item[key], fmt["number"])
            _height(sheet, row, 30)
            row += 1

    if grouped:
        _group_sheets(book, data, subtitle, styles)
    for history in (() if grouped else (False, True)):
        title = "Riwayat" if history else "Status ayam"
        rows = data["history" if history else "birds"]
        columns = [("Tanggal catatan", 19), ("Kode ayam", 21), ("Kandang", 18), ("Kondisi", 14),
                   ("ID catatan" if history else "Sumber status", 22), ("Kode kasus", 20), ("Catatan", 52),
                   ("Pelapor", 26), ("Dikoreksi oleh", 26)]
        hint = ("Semua pencatatan selama bulan pilihan. Ayam yang sama dapat muncul beberapa kali."
                if history else "Satu baris per ayam. Tanggal menunjukkan kapan status terakhir dicatat.")
        hint += " Pelapor adalah pencatat awal. Kolom koreksi menunjukkan pengubah terakhir."
        for sheet, row, entries in _pages(book, title, subtitle, rows, columns, [hint], styles):
            for i, item in enumerate(entries):
                fmt = styles["odd" if i % 2 else "even"]
                key = item["status"]
                sheet.write(row, 0, date.fromisoformat(item["date"]), fmt["date"])
                for col, field in ((1, "bird"), (2, "coop"), (5, "case_id"), (6, "note")):
                    sheet.write(row, col, str(item.get(field) or ""), fmt["text"])
                reporter = item.get("reporter") or "Data lama"
                corrected_by = item.get("corrected_by") or ""
                sheet.write(row, 7, reporter, fmt["text"])
                sheet.write(row, 8, corrected_by, fmt["text"])
                sheet.write(row, 3, STATUS[key], styles[key])
                if history:
                    sheet.write(row, 4, item["id"], fmt["number"])
                else:
                    sheet.write(row, 4, "Bulan sebelumnya" if item["carried"] else "Bulan pilihan", fmt["text"])
                note = str(item.get("note") or "")
                lines = sum(max(1, ceil(len(part) / 45)) for part in note.split("\n"))
                lines = max(lines, ceil(len(reporter) / 20), ceil(len(corrected_by) / 20))
                _height(sheet, row, min(400, max(32, 16 * lines + 6)))
                row += 1

    output = BytesIO()
    book.save(output)
    return output.getvalue()

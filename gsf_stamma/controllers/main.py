from odoo import http
from odoo.http import content_disposition, request

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


class Rostlangd(http.Controller):

    @http.route("/gsf_stamma/rostlangd/<int:stamma_id>/xlsx", type="http", auth="user")
    def xlsx(self, stamma_id):
        stamma = request.env["gsf.stamma"].browse(stamma_id).exists()
        if not stamma:
            return request.not_found()
        stamma.check_access("read")
        data = stamma._rostlangd_xlsx()
        return request.make_response(data, headers=[
            ("Content-Type", XLSX),
            ("Content-Disposition", content_disposition(f"Röstlängd {stamma.date} {stamma.name}.xlsx")),
        ])

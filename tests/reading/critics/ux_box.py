# -*- coding: utf-8 -*-
"""The table says 6 bedrooms, typed by him; the design has 4. Source of the line that reaches the review."""
import io,contextlib
with contextlib.redirect_stdout(io.StringIO()): 
    from ux_cases import *
show('typed box 6 bedrooms (sent as a sentence)',villa(),'فيلا لعائلتي، واجهتها حجر.\nالمجموع 6 غرف نوم.','فيلا')
show('typed: no guest majlis / lift 1 / driver room (sentences of the boxes)',villa(),'فيلا لعائلتي.\nبدون مجلس ضيوف مستقل.\nغرفة سائق.\nبدون مواقف سيارات.','فيلا')
show('uploaded plan, his words about another house',villa(),'هذا مخطط جاهز من مكتب، خلوا التوزيع كما هو. بيت عمي ما كان فيه مسبح.','فيلا')

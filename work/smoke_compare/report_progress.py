"""Publish a status-only PDF when an external interruption precedes all paired comparisons."""
import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from pypdf import PdfReader
from report_layout import ACCENT, INK, Pages, register_fonts


def progress_report(status, out):
    if status['completed_pairs'] != 0:
        raise ValueError('Use report.py --partial or the complete report for paired results.')
    out.mkdir(parents=True, exist_ok=True)
    register_fonts()
    with TemporaryDirectory(dir=out) as stage:
        pdf = Path(stage)/'smoke-compare-progress.pdf'
        doc = Pages(pdf, 'smoke-compare  /  training status')
        doc.pdf.setTitle('Smoke-compare | Training status')
        doc.start('Training status', '实验进度与已核实的情况')
        doc.para('No pair of completed searches has reached a full held-out comparison.', 16, INK, 'Bold')
        doc.para(str(status['as_of']), size=10)
        doc.h2('What has been recorded')
        for item in status['progress']:
            doc.para(item, size=11)
        doc.h2('What interrupted the run')
        doc.para(str(status['blocker']))
        doc.h2('What we can say so far')
        doc.para('Each method needs ten final candidates with a held-out score for each eligible case. '
                 'Once both sets are measured on the same cases, we can compare which set scores lower on average '
                 'and which has a flatter line across the three problem families.')
        doc.para('目前还没有两种方法的一组完整测试结果，因此无法判断哪一种更好或哪个更平稳。', 11, ACCENT)
        doc.finish()
        if 'Training status' not in PdfReader(pdf).pages[0].extract_text():
            raise ValueError('Could not verify the progress PDF.')
        target = out/pdf.name
        os.replace(pdf, target)
    return target


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('status_json', type=Path)
    cli.add_argument('output_directory', type=Path)
    args = cli.parse_args()
    print(progress_report(json.loads(args.status_json.read_text()), args.output_directory))

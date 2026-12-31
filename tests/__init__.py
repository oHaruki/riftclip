"""python -m unittest"""
import os
import tempfile

os.environ["RIFTCLIP_DATA"] = tempfile.mkdtemp()  # before anything of riftclip is loaded: the real videos stay out of this

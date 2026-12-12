"""Run the existing MathEd application with its tutor chat enabled."""
import os
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
from app import app
from chat_integration import init_chat
import app as core
from platform_features import init_platform

if 'tutor_chat' not in app.blueprints:
    init_chat(app)

init_platform(app, core)
from material_editor import init_material_editor
init_material_editor(app, core)

from curator_management import init_curator_management
init_curator_management(app, core)

from grade_access import init_grade_access
init_grade_access(app, core)

from question_images import init_question_images
init_question_images(app, core)

from lesson_bundles import init_lesson_bundles
init_lesson_bundles(app, core)

from variant_tests import init_variant_tests
init_variant_tests(app, core)

from test_timer import init_test_timer
init_test_timer(app)

from formula_library import init_formula_library
init_formula_library(app, core)

from homework import init_homework
init_homework(app, core)

from messaging import init_messaging
init_messaging(app, core)

from device_access import init_device_access
init_device_access(app, core)

from methodology_tests import init_methodology_tests
init_methodology_tests(app, core)

from graduate_sections import init_graduate_sections
init_graduate_sections(app, core)

from student_materials import init_student_materials
init_student_materials(app, core)

from profile_photos import init_profile_photos
init_profile_photos(app, core)

from word_materials import init_word_materials
init_word_materials(app, core)

from question_choices import init_question_choices
init_question_choices(app, core)

from visitor_statistics import init_visitor_statistics
init_visitor_statistics(app)

from learning_catalog import init_learning_catalog
init_learning_catalog(app, core)

if __name__ == '__main__':
    app.run(debug=False)

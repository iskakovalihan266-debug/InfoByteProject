"""Keep edited quiz content identifiable on subsequent catalogue seeds."""
from alembic import op
import sqlalchemy as sa

revision = "d3284e12fa70"
down_revision = "c74102ab9e35"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("practice_quiz_questions", sa.Column("seed_key", sa.String(24), nullable=True))
    op.create_unique_constraint("uq_practice_question_seed", "practice_quiz_questions", ["seed_key"])
    op.create_index("ix_practice_open_expiry", "practice_exam_attempts", ["expires_at"],
                    postgresql_where=sa.text("completed_at IS NULL"))


def downgrade():
    op.drop_index("ix_practice_open_expiry", table_name="practice_exam_attempts")
    op.drop_constraint("uq_practice_question_seed", "practice_quiz_questions", type_="unique")
    op.drop_column("practice_quiz_questions", "seed_key")

"""The text of a letter, asked of the mailbox when it is needed."""
import html


def body_of(ctx, row):
    return html.unescape(ctx.connector("email", "letter", {"ref": row["ref"]})["body"])

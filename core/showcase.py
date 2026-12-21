"""Small, wholly synthetic academic sample and retrieval evaluation cases."""

import io

from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

SHOWCASE_SLUG = 'amisangrah-demo-institute'
PAPERS = [
    ('DEMO-OS-2023', 'DEMO501', 'Operating Systems', 2023, [
        'What is a process synchronization mechanism? Explain semaphores and mutual exclusion.',
        'Explain deadlocks and the four necessary conditions. What is circular wait?',
    ]),
    ('DEMO-OS-2024', 'DEMO501', 'Operating Systems', 2024, [
        'What is a process synchronization mechanism? Explain semaphores and mutual exclusion.',
        'Compare deadlock prevention and avoidance. Discuss resource allocation graphs.',
    ]),
    ('DEMO-DB-2023', 'DEMO502', 'Database Systems', 2023, [
        'Explain SQL normalization. Define first, second and third normal forms.',
        'What is a database transaction? Discuss atomicity and isolation.',
    ]),
    ('DEMO-DB-2024', 'DEMO502', 'Database Systems', 2024, [
        'Explain SQL normalization. Define first, second and third normal forms.',
        'Describe indexing strategies and query execution plans in PostgreSQL.',
    ]),
    ('DEMO-AI-2024', 'DEMO503', 'Applied AI', 2024, [
        'Describe a neural network. Explain backpropagation and gradient descent.',
        'What is an embedding? Explain cosine similarity for semantic retrieval.',
    ]),
]
EVALUATION_CASES = [
    ('process synchronization semaphores', {('DEMO-OS-2023', 1), ('DEMO-OS-2024', 1)}),
    ('deadlocks circular wait', {('DEMO-OS-2023', 2), ('DEMO-OS-2024', 2)}),
    ('SQL normalization', {('DEMO-DB-2023', 1), ('DEMO-DB-2024', 1)}),
    ('PostgreSQL query execution plans', {('DEMO-DB-2024', 2)}),
    ('neural networks backpropagation', {('DEMO-AI-2024', 1)}),
    ('cosine similarity semantic retrieval', {('DEMO-AI-2024', 2)}),
    ('thermodynamics enthalpy', set()),
]


def synthetic_pdf(title, pages):
    writer = PdfWriter()
    writer.add_metadata({'/Title': title, '/Subject': 'Synthetic showcase questions; not an actual university examination.'})
    for text in pages:
        page = writer.add_blank_page(width=612, height=792)
        font = DictionaryObject({NameObject('/Type'): NameObject('/Font'), NameObject('/Subtype'): NameObject('/Type1'), NameObject('/BaseFont'): NameObject('/Helvetica')})
        page[NameObject('/Resources')] = DictionaryObject({NameObject('/Font'): DictionaryObject({NameObject('/F1'): font})})
        lines = ['AmiSangrah Intelligence — Synthetic demonstration'.replace('—', '-'), title, text]
        escaped = [line.replace('\\', '\\\\').replace('(', '\\(').replace(')', '\\)') for line in lines]
        stream = DecodedStreamObject()
        stream.set_data(('BT /F1 11 Tf 50 730 Td 20 TL ' + ' T* '.join(f'({line}) Tj' for line in escaped) + ' ET').encode('ascii'))
        page.replace_contents(stream)
    output = io.BytesIO()
    writer.write(output)
    return output.getvalue()

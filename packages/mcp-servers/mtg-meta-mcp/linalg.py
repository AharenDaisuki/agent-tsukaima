"""Small dense matrix operations.

Source: https://github.com/j6e/mtg-meta-analyzer/blob/master/src/lib/algorithms/linalg.ts
License: MIT. This file is a Python rewrite of that TypeScript module.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Matrix:
    rows: int
    cols: int
    data: list[float]


def zeros(rows: int, cols: int) -> Matrix:
    return Matrix(rows, cols, [0.0] * (rows * cols))


def from_array(rows: int, cols: int, values: list[float]) -> Matrix:
    matrix = zeros(rows, cols)
    matrix.data = list(values)
    return matrix


def get(matrix: Matrix, i: int, j: int) -> float:
    return matrix.data[i * matrix.cols + j]


def clone(matrix: Matrix) -> Matrix:
    return Matrix(matrix.rows, matrix.cols, list(matrix.data))


def mat_add(left: Matrix, right: Matrix) -> Matrix:
    result = zeros(left.rows, left.cols)
    result.data = [a + b for a, b in zip(left.data, right.data, strict=True)]
    return result


def diag_mat(values: list[float]) -> Matrix:
    size = len(values)
    matrix = zeros(size, size)
    for i, value in enumerate(values):
        matrix.data[i * size + i] = value
    return matrix


def xtwx(matrix: Matrix, weights: list[float]) -> Matrix:
    n = matrix.rows
    p = matrix.cols
    result = zeros(p, p)
    for j in range(p):
        for k in range(j, p):
            total = 0.0
            for i in range(n):
                total += matrix.data[i * p + j] * weights[i] * matrix.data[i * p + k]
            result.data[j * p + k] = total
            result.data[k * p + j] = total
    return result


def xtv(matrix: Matrix, vector: list[float]) -> list[float]:
    result = [0.0] * matrix.cols
    for j in range(matrix.cols):
        total = 0.0
        for i in range(matrix.rows):
            total += matrix.data[i * matrix.cols + j] * vector[i]
        result[j] = total
    return result


def cholesky(matrix: Matrix) -> Matrix:
    size = matrix.rows
    lower = clone(matrix)
    for j in range(size):
        total = 0.0
        for k in range(j):
            total += lower.data[j * size + k] * lower.data[j * size + k]
        diagonal = lower.data[j * size + j] - total
        if diagonal <= 0:
            raise ValueError("Matrix is not positive definite")
        lower.data[j * size + j] = diagonal**0.5
        for i in range(j + 1, size):
            partial = 0.0
            for k in range(j):
                partial += lower.data[i * size + k] * lower.data[j * size + k]
            lower.data[i * size + j] = (lower.data[i * size + j] - partial) / lower.data[
                j * size + j
            ]
        for i in range(j):
            lower.data[i * size + j] = 0.0
    return lower


def cholesky_solve(matrix: Matrix, rhs: list[float]) -> list[float]:
    size = matrix.rows
    lower = cholesky(matrix)
    y = [0.0] * size
    for i in range(size):
        total = 0.0
        for j in range(i):
            total += lower.data[i * size + j] * y[j]
        y[i] = (rhs[i] - total) / lower.data[i * size + i]
    x = [0.0] * size
    for i in range(size - 1, -1, -1):
        total = 0.0
        for j in range(i + 1, size):
            total += lower.data[j * size + i] * x[j]
        x[i] = (y[i] - total) / lower.data[i * size + i]
    return x


def cholesky_inverse(matrix: Matrix) -> Matrix:
    size = matrix.rows
    inverse = zeros(size, size)
    for i in range(size):
        unit = [0.0] * size
        unit[i] = 1.0
        column = cholesky_solve(matrix, unit)
        for j in range(size):
            inverse.data[j * size + i] = column[j]
    return inverse

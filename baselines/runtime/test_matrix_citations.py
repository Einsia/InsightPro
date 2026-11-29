import unittest
from citations import extract


class MatrixCitationTests(unittest.TestCase):
    def test_middle_kernel_row_is_not_a_paper(self):
        ids,literals=extract({'method':'Blur with a fixed 3×3 kernel [[1,2,1],[2,4,2],[1,2,1]]/16; see [20134].'})
        self.assertEqual(ids,[20134])
        self.assertEqual(len(literals),3)
        self.assertIn('[2,4,2]',[x['text'] for x in literals])

    def test_real_small_id_citations_still_require_evidence(self):
        ids,_=extract({'method':'See [2], [4] and [2,4,2]; kernel [[1,2],[3,4]].'})
        self.assertEqual(ids,[2,4])

    def test_multiple_matrices_and_citations(self):
        ids,_=extract({'method':'A=[[1,2],[3,4],[5,6]]; B=[[7,8],[9,10]]; related work [111743,20134].'})
        self.assertEqual(ids,[20134,111743])

    def test_nonnumeric_brackets_are_not_matrix_evidence(self):
        ids,_=extract({'method':'[[1,2], text, [2,4,2], [1,2]] and [4].'})
        self.assertEqual(ids,[2,4])

    def test_duplicate_middle_row_elsewhere_is_still_citation(self):
        ids,_=extract({'method':'[[1,2,1],[2,4,2],[1,2,1]]; see also reference [2,4,2].'})
        self.assertEqual(ids,[2,4])

    def test_chinese_adjacent_citation_and_ascii_index(self):
        # Kept in Chinese on purpose: a CJK character directly before "[" must still count as a citation, as in the
        # Chinese baseline reports ("see [20134]; array x[2] and v[4].").
        ids,_=extract({'method':'参考[20134]，数组 x[2] 与 v[4]。'})
        self.assertEqual(ids,[20134])


if __name__=='__main__':unittest.main()

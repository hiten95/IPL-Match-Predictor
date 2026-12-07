CREATE VIEW IF NOT EXISTS season_split AS
SELECT matches.*,
       CASE WHEN match_date < '2025-01-01' THEN 'train'
            WHEN match_date < '2026-01-01' THEN 'validation'
            ELSE 'test' END AS split
FROM matches
WHERE Winner IS NOT NULL
  AND match_date >= '2008-01-01' AND match_date < '2027-01-01';

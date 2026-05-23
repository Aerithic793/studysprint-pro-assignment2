USE flashcards_app;

INSERT INTO users (id, name, email, password_hash, role, active) VALUES
(1, 'Admin User', 'admin@studysprint.local', 'scrypt:32768:8:1$Qm8qSYHAhjCtyq9Y$38fc6c4ca39258ef4eff8950a8f9f209534b897169e0e8166ba5e272107e783e1dbb091195a81203322b5c5305485d0561a7f7e87f55422b5a23a89fca6e1b29', 'admin', TRUE),
(2, 'Demo Student', 'student@studysprint.local', 'scrypt:32768:8:1$jzj8F3Y90a1HQqHR$67d0914ffb5511fc188c01aec5d94765eb7a633e2d3775d60b8e6238be81002f0ddf0804111f4c90208698ea829a377b37e25034e23906a3885086c1e818e6a7', 'student', TRUE);

INSERT INTO flashcards (id, user_id, question, answer, category, mastered) VALUES
(1, 2, 'What does CRUD stand for?', 'Create, Read, Update, and Delete.', 'Web Basics', FALSE),
(2, 2, 'Why is a single-page app useful for this assignment?', 'It keeps interactions on one page and updates data dynamically without full page reloads.', 'Frontend', FALSE),
(3, 2, 'What SQL command adds a new record?', 'INSERT INTO table_name (...) VALUES (...);', 'Database', FALSE),
(4, 2, 'Which CSS layout is useful for responsive dashboards?', 'CSS Grid is ideal for two-dimensional layouts that need rows and columns.', 'CSS', FALSE),
(5, 2, 'What does fetch() return before the response body is read?', 'It returns a Promise that resolves to a Response object.', 'JavaScript', FALSE),
(6, 2, 'When should a flashcard be marked mastered?', 'When you can recall the answer quickly and accurately without hesitation.', 'Study Skills', TRUE);

INSERT INTO view_history (user_id, flashcard_id, action) VALUES
(2, 1, 'created'),
(2, 2, 'created'),
(2, 3, 'created'),
(2, 4, 'created'),
(2, 5, 'created'),
(2, 6, 'mastered');

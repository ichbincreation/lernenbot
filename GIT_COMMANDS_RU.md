# Git в LernenBot

Этот файл нужен как быстрая памятка:
- где лежит проект
- где лежит Git
- какие команды использовать каждый день

## Где всё хранится

Ваш проект лежит здесь:

```bash
/Users/daniltubalin/Desktop/LernenBot
```

Git-история хранится внутри скрытой папки:

```bash
/Users/daniltubalin/Desktop/LernenBot/.git
```

Важно:
- сама рабочая папка проекта: `LernenBot`
- скрытая служебная папка Git: `.git`
- именно в `.git` хранятся коммиты, ветки и история изменений

## Как попасть в проект

Открыть проект в терминале:

```bash
cd /Users/daniltubalin/Desktop/LernenBot
```

Посмотреть, что папка `.git` реально есть:

```bash
ls -la
```

Если в списке есть `.git`, значит Git уже подключён.

## Базовые команды Git

Проверить состояние файлов:

```bash
git status
```

Посмотреть историю коммитов:

```bash
git log --oneline --decorate --graph
```

Добавить все изменения:

```bash
git add .
```

Сделать коммит:

```bash
git commit -m "Короткое описание изменений"
```

## Обычный рабочий цикл

Когда что-то поменяли в проекте:

```bash
cd /Users/daniltubalin/Desktop/LernenBot
git status
git add .
git commit -m "Описание того, что изменили"
```

## Полезные команды

Посмотреть, что изменилось:

```bash
git diff
```

Посмотреть список коммитов коротко:

```bash
git log --oneline -n 10
```

Посмотреть текущую ветку:

```bash
git branch
```

## Как сохранить важную версию

Сделать коммит:

```bash
git add .
git commit -m "Описание изменений"
```

Потом сразу поставить понятный тег:

```bash
git tag v1-grammar-milestone
```

Так вы сможете помнить не случайный hash, а имя версии.

Проверить теги:

```bash
git tag
```

## Как вернуться назад

Посмотреть историю:

```bash
git log --oneline --decorate -n 10
```

Безопасно отменить последний коммит новым коммитом:

```bash
git revert HEAD
```

Жёстко вернуться к конкретной сохранённой версии:

```bash
git reset --hard v1-grammar-milestone
```

Или по hash:

```bash
git reset --hard 3d71797
```

Если хотите просто временно посмотреть старую версию:

```bash
git checkout v1-grammar-milestone
```

Вернуться обратно на основную ветку:

```bash
git checkout main
```

## Если захотите GitHub

После создания репозитория на GitHub:

```bash
git remote add origin ССЫЛКА_НА_РЕПОЗИТОРИЙ
git push -u origin main
```

Потом отправка изменений будет такой:

```bash
git push
```

## Как понять, что всё сохранено

Если после коммита выполнить:

```bash
git status
```

и увидеть:

```bash
nothing to commit, working tree clean
```

значит текущие изменения уже сохранены в Git.

## Самые важные команды

Если запомнить только 4 команды, то вот они:

```bash
cd /Users/daniltubalin/Desktop/LernenBot
git status
git add .
git commit -m "Описание изменений"
```

# CorregIA no Windows: instalar, usar, atualizar e desinstalar

O CorregIA roda inteiro no seu computador: as perguntas e os documentos não saem da máquina.
A internet só é usada durante a instalação e as atualizações.

## Do que você precisa

| Item | Mínimo | Recomendado |
|---|---|---|
| Sistema | Windows 10 (versão 1809 ou mais nova) ou Windows 11, 64 bits | Windows 11 |
| Memória RAM | 8 GB | 16 GB |
| Espaço livre em disco | ~13 GB (com o modelo recomendado) | 20 GB |
| Processador | 64 bits com AVX2 (fabricado de 2015 em diante) | — |
| Placa de vídeo | não precisa | NVIDIA deixa as respostas mais rápidas |
| Internet | só na instalação: de 6 a 15 GB, conforme o modelo | — |
| Permissão | não precisa ser administrador | — |

O instalador confere a sua máquina e mostra esta tabela antes de começar.

## Instalar

1. Baixe o arquivo **`Instalar_CorregIA.bat`** em
   <https://github.com/Croncl/previdIA_MBA/releases/download/corregia-windows/Instalar_CorregIA.bat>.
   Se o navegador avisar que o arquivo "pode ser perigoso", escolha **Manter**.
2. Dê dois cliques no arquivo. Se aparecer **"O Windows protegeu o computador"**, clique em
   **Mais informações** e depois em **Executar assim mesmo**. O aviso aparece porque o arquivo não tem
   assinatura digital.
3. Na janela que abrir:
   - confira os requisitos (OK, ATENÇÃO ou INSUFICIENTE para cada item);
   - escolha o modelo de linguagem: aperte **Enter** para ficar com o recomendado (**Qwen 3.5 4B**);
   - confirme com **S**.
4. Aguarde. Leva de 15 minutos a 1 hora, conforme a internet. Se a instalação parar no meio (queda de internet,
   computador desligado), rode o mesmo arquivo de novo: ela continua de onde parou.

Tudo fica na pasta `%LOCALAPPDATA%\CorregIA`, só para o seu usuário.

### Modelos disponíveis

| Modelo | Download | RAM mínima / recomendada | Quando escolher |
|---|---|---|---|
| **Qwen 3.5 4B** (recomendado) | ~3,4 GB | 8 / 16 GB | Respostas mais rápidas (~7 s); serve para a maioria das máquinas |
| Gemma 4 12B | ~8 GB | 16 / 24 GB | Acerta um pouco mais, mas é cerca de 2x mais lento |
| Qwen 3.5 9B Q8 | ~11 GB | 24 / 32 GB | Maior acerto na busca; só para máquinas com bastante memória |

## Usar

- Abra pelo atalho **CorregIA** na área de trabalho ou no menu Iniciar.
- Ele abre numa **janela própria**. A primeira pergunta depois de abrir demora um pouco mais, enquanto o modelo
  é carregado.
- **Funciona em uma janela por vez.** Se você abrir de novo (outra aba, outro navegador), a nova janela avisa
  e oferece **"Usar nesta aba"**. Ao aceitar, a outra janela fica desativada.
- **Para encerrar, basta fechar a janela.** O CorregIA se desliga sozinho 30 segundos depois e libera a
  memória. Se uma inclusão de documento estiver em andamento, ele espera ela terminar.
- **Para fechar na hora** (por exemplo, se a janela travou), use **menu Iniciar > CorregIA > Parar CorregIA**.
- Nada disso usa Docker. Os arquivos `INICIAR_`/`PARAR_CorregIA_Docker.bat` da pasta `scripts/windows_docker/` do
  repositório são de outra forma de instalação (com Docker Desktop) e não servem para a versão instalada aqui.

## Atualizar ou trocar o modelo

Abra **menu Iniciar > CorregIA > Atualizar CorregIA**, ou rode de novo o `Instalar_CorregIA.bat`.
Ele mostra a versão instalada e a mais recente, e oferece:

1. **Atualizar** para a versão mais recente. As conversas, os documentos que você incluiu e o modelo são
   mantidos.
2. **Trocar o modelo** de linguagem.
3. **Reparar**: refaz o que estiver faltando (bibliotecas, modelos, atalhos).
4. **Desinstalar**.

## Desinstalar

Use **menu Iniciar > CorregIA > Desinstalar CorregIA**, ou **Configurações > Aplicativos > CorregIA >
Desinstalar**. O desinstalador:

- pergunta se você quer guardar uma cópia das conversas na pasta **Documentos**;
- remove o programa, os modelos baixados para ele, a base de normas, os atalhos e a pasta `%LOCALAPPDATA%\CorregIA`;
- se o Ollama já existia na máquina antes do CorregIA, não o remove. Só pergunta se deve apagar os modelos que o
  CorregIA baixou.

## Problemas comuns

| Sintoma | O que fazer |
|---|---|
| A instalação parou com ERRO | Rode o instalador de novo: ele continua de onde parou. O registro fica em `%LOCALAPPDATA%\CorregIA\logs\instalacao.log`. |
| "Outro programa está usando a porta 7861" | Feche o outro programa (ou reinicie o computador) e abra o CorregIA de novo. |
| A janela mostra "O CorregIA foi encerrado" | A janela ficou sem conexão (por exemplo, depois de o computador hibernar). Abra pelo atalho de novo. |
| Respostas muito lentas | Feche outros programas pesados ou troque para o Qwen 3.5 4B (Atualizar CorregIA > Trocar o modelo). |
| Rede da empresa bloqueia downloads | Peça liberação de `github.com`, `codeload.github.com`, `objects.githubusercontent.com`, `astral.sh`, `ollama.com`, `registry.ollama.ai`, `pypi.org`, `files.pythonhosted.org`, `download.pytorch.org` e `huggingface.co`. |

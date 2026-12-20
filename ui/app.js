/* ==========================================================================
   Estoque DS — lógica da interface
   ========================================================================== */

/* Ícones em SVG: herdam a cor do tema. Emoji ignora o CSS e sai com a cor
   que o Windows quiser -- o ⚠ saía amarelo no meio de um app laranja. */
const ICO = {
  aviso:  '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4"/><path d="M12 17h.01"/></svg>',
  carro:  '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M19 17h2c.6 0 1-.4 1-1v-3c0-.9-.7-1.7-1.5-1.9C18.7 10.6 16 10 16 10s-1.3-1.4-2.2-2.3c-.5-.4-1.1-.7-1.8-.7H5c-.6 0-1.1.4-1.4.9l-1.4 2.9A3.7 3.7 0 0 0 2 12v4c0 .6.4 1 1 1h2"/><circle cx="7" cy="17" r="2"/><path d="M9 17h6"/><circle cx="17" cy="17" r="2"/></svg>',
  camera: '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14.5 4h-5L7 7H4a2 2 0 0 0-2 2v9a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2V9a2 2 0 0 0-2-2h-3l-2.5-3Z"/><circle cx="12" cy="13" r="3.5"/></svg>',
};

/* ---------------------------------------------------------------- ponte */
const temPy = () => window.pywebview && window.pywebview.api;

async function api(metodo, ...args){
  try{
    if(temPy()) return await window.pywebview.api[metodo](...args);
    return await mock(metodo, args);
  }catch(e){ return {ok:false, erro:String(e)}; }
}

/* mock mínimo só para abrir o index.html num navegador e conferir o layout */
async function mock(metodo, args){
  const M = (window.__mock ||= {cats:[], itens:[], mov:[], seqC:1, seqI:1, aberto:false});
  const agora = () => new Date().toISOString().slice(0,16).replace('T',' ');
  const mockCaixa = () => ({
    hoje:   {valor:0, custo:0, lucro:0, margem:0, vendas:0, pecas_venda:0, pecas_ajuste:0,
             ticket:0, desconto:0, sem_valor:0, pecas_sem_custo:0, pecas_custo_de_hoje:0},
    semana: {valor:0, custo:0, lucro:0, margem:0, vendas:0, pecas_venda:0, pecas_ajuste:0,
             ticket:0, desconto:0, sem_valor:0, pecas_sem_custo:0, pecas_custo_de_hoje:0},
    mes:    {valor:0, custo:0, lucro:0, margem:0, vendas:0, pecas_venda:0, pecas_ajuste:0,
             ticket:0, desconto:0, sem_valor:0, pecas_sem_custo:0, pecas_custo_de_hoje:0},
    top:[]});
  const nomeCat = id => (M.cats.find(c=>c.id==id)||{}).nome||'';
  const comCat = i => ({...i, categoria:nomeCat(i.categoria_id)});
  switch(metodo){
    case 'dashboard': return {ok:true, total:M.itens.length,
      unidades:M.itens.reduce((s,i)=>s+i.quantidade,0), categorias_qtd:M.cats.length,
      valor:M.itens.reduce((s,i)=>s+i.preco*i.quantidade,0),
      recentes:[...M.itens].reverse().slice(0,6).map(comCat),
      categorias:M.cats.map(c=>({...c,itens:M.itens.filter(i=>i.categoria_id==c.id).length})),
      baixos:M.itens.filter(i=>i.quantidade<=2).map(comCat), movimentos:M.mov.slice(0,8),
      duplicados:0, estoque_minimo:2, caixa:(M.caixa ||= mockCaixa())};
    case 'bip_buscar': {
      const f=(args[0]||'').trim().toLowerCase();
      if(!f) return {ok:true,itens:[]};
      return {ok:true, itens:M.itens.map(comCat).filter(i =>
        i.codigo.toLowerCase().includes(f) || (i.nome||'').toLowerCase().includes(f)
        || i.categoria.toLowerCase().includes(f))};
    }
    case 'consultar_codigo': {
      const cod=(args[0]||'').trim();
      const itens=M.itens.filter(i=>i.codigo===cod).map(comCat);
      return {ok:true, codigo:cod, encontrado:!!itens.length, itens,
        total_unidades:itens.reduce((s,i)=>s+i.quantidade,0),
        valor_total:itens.reduce((s,i)=>s+i.preco*i.quantidade,0),
        historico:M.mov.filter(m=>m.codigo===cod).slice(0,6), estoque_minimo:2};
    }
    case 'bip_categorias': return {ok:true, categorias:M.cats.map(c=>({...c,
      itens:M.itens.filter(i=>i.categoria_id==c.id).length,
      unidades:M.itens.filter(i=>i.categoria_id==c.id).reduce((s,i)=>s+i.quantidade,0),
      valor:M.itens.filter(i=>i.categoria_id==c.id).reduce((s,i)=>s+i.preco*i.quantidade,0)}))};
    case 'bip_itens': return {ok:true, itens:M.itens.filter(i=>i.categoria_id==args[0])};
    case 'item_ler': {
      const it=M.itens.find(i=>i.id==args[0]);
      return it ? {ok:true, item:comCat(it)} : {ok:false, erro:'Item não encontrado.'};
    }
    case 'bip_deploy': {
      const d=args[0];
      if(!d.itens||!d.itens.length) return {ok:false,erro:'Nenhum código bipado.'};
      let cid;
      if(d.categoria_id) cid=+d.categoria_id;
      else{
        const nome=(d.nome_nova||'').trim();
        if(!nome) return {ok:false,erro:'Dê um nome para a categoria.'};
        if(M.cats.some(c=>c.nome.toLowerCase()===nome.toLowerCase()))
          return {ok:false,erro:'Já existe uma categoria com esse nome.'};
        cid=M.seqC++; M.cats.push({id:cid,nome,criado_em:agora()});
      }
      let ordem=M.itens.filter(i=>i.categoria_id==cid).length, novos=0, somados=0;
      d.itens.forEach(it=>{
        const ex=M.itens.find(i=>i.categoria_id==cid && i.codigo===it.codigo);
        if(ex){ ex.quantidade+=it.quantidade; if(it.nome)ex.nome=it.nome;
                if(+it.custo){ ex.custo=+it.custo; ex.custo_estimado=0; ex.preco=vendaDe(it.custo); } somados++; }
        else{ M.itens.push({id:M.seqI++,categoria_id:cid,ordem:++ordem,codigo:it.codigo,
                nome:it.nome,custo:+it.custo||0,custo_estimado:0,preco:vendaDe(it.custo),
                quantidade:it.quantidade,minimo:0,
                criado_em:agora(),atualizado_em:agora()}); novos++; }
      });
      return {ok:true,categoria_id:cid,salvos:d.itens.length,novos,somados};
    }
    case 'item_ajustar': {
      const it=M.itens.find(i=>i.id==args[0]); if(!it) return {ok:false,erro:'Item não encontrado.'};
      it.quantidade=Math.max(0,it.quantidade+ +args[1]);
      M.mov.unshift({id:M.mov.length+1,codigo:it.codigo,nome:it.nome,delta:+args[1],
        saldo:it.quantidade,motivo:args[2],criado_em:agora()});
      return {ok:true,quantidade:it.quantidade};
    }
    case 'item_atualizar': {
      const it=M.itens.find(i=>i.id==args[0]); if(!it) return {ok:false,erro:'Item não encontrado.'};
      const tirou = (it.quantidade||0) - (+args[3]||0);
      if(tirou > 0 && args[6] === 'venda'){
        const total = (+it.preco||0) * tirou, custo = (+it.custo||0) * tirou;
        M.caixa ||= mockCaixa();
        ['hoje','semana','mes'].forEach(k => {
          const p = M.caixa[k];
          p.valor += total; p.custo += custo; p.lucro = p.valor - p.custo;
          p.margem = p.valor ? p.lucro / p.valor : 0;
          p.vendas += 1; p.pecas_venda += tirou;
        });
      }
      Object.assign(it,{nome:args[1],quantidade:+args[3]||0,minimo:+args[4]||0});
      if(args[5] !== undefined)
        it.tarifa_ml = String(args[5]).trim() === '' ? null : +args[5];
      if(args[2] !== '' && Math.abs((+args[2]||0) - (+it.custo||0)) > 0.004)
        Object.assign(it,{custo:+args[2]||0, custo_estimado:0, preco:vendaDe(args[2])});
      it.preco_ml = vendaMl(it.custo, it.tarifa_ml) || 0;
      return {ok:true};
    }
    case 'item_excluir': M.itens=M.itens.filter(i=>i.id!=args[0]); return {ok:true};
    case 'aplicacoes_ler': {
      const it=M.itens.find(i=>i.id==args[0]);
      return {ok:true, aplicacoes:(it && it.aplicacoes) || []};
    }
    case 'aplicacoes_salvar': {
      const it=M.itens.find(i=>i.id==args[0]); if(!it) return {ok:false,erro:'Item não encontrado.'};
      it.aplicacoes=(args[1]||[]).filter(a=>a.brand||a.model);
      it.aplicacoes_qtd=it.aplicacoes.length;
      return {ok:true, aplicacoes:it.aplicacoes, quantas:it.aplicacoes.length};
    }
    case 'movimentos': return {ok:true, movimentos:M.mov.slice(0,args[0]||60)};
    case 'config_ler': return {ok:true, estoque_minimo:2, som_bip:true, db:'(navegador)'};
    case 'precificacao_ler': return {ok:true, parametros:(M.precos ||= PRECOS),
      com_custo_real:M.itens.filter(i=>+i.custo && !i.custo_estimado).length,
      estimadas:M.itens.filter(i=>i.custo_estimado).length,
      sem_tarifa:M.itens.filter(i=>+i.custo && i.tarifa_ml == null).length};
    case 'precificacao_salvar': {
      M.precos = args[0]; PRECOS = args[0];
      let refeitos = 0;
      M.itens.forEach(i => { if(+i.custo && !i.custo_estimado){
        const novo = vendaDe(i.custo);
        if(Math.abs(novo - (+i.preco || 0)) > 0.004){ i.preco = novo; refeitos++; }
        i.preco_ml = vendaMl(i.custo, i.tarifa_ml) || 0;
      }});
      return {ok:true, parametros:args[0], refeitos};
    }
    case 'config_salvar': return {ok:true};
    case 'despesas_listar': {
      const D = (M.despesas ||= []);
      const hoje = new Date().toISOString().slice(0,10);
      const f = args[0] || '';
      const vis = D.filter(d => f === 'pagar' ? !d.pago : f === 'pagos' ? d.pago
        : f === 'atrasadas' ? (!d.pago && d.vencimento && d.vencimento < hoje) : true);
      const soma = (p) => D.filter(p).reduce((s,d)=>s+ +d.valor, 0);
      return {ok:true, despesas:vis, categorias:[
        {chave:'pecas',rotulo:'Compra de peças'},{chave:'boleto',rotulo:'Boleto / fornecedor'},
        {chave:'prolabore',rotulo:'Pró-labore'},{chave:'salario',rotulo:'Salário e encargos'},
        {chave:'aluguel',rotulo:'Aluguel'},{chave:'contas',rotulo:'Água, luz, internet'},
        {chave:'imposto',rotulo:'Imposto e taxa'},{chave:'ferramenta',rotulo:'Ferramenta ou equipamento'},
        {chave:'marketing',rotulo:'Marketing e anúncios'},{chave:'outro',rotulo:'Outro'}],
        resumo:{mes_pago:soma(d=>d.pago), mes_a_pagar:soma(d=>!d.pago),
          mes_total:soma(()=>true), lancamentos:D.length,
          atrasado:soma(d=>!d.pago && d.vencimento && d.vencimento<hoje),
          atrasadas:D.filter(d=>!d.pago && d.vencimento && d.vencimento<hoje).length,
          semana:0, semana_quantas:0, por_categoria:[]}};
    }
    case 'despesa_salvar': {
      const D = (M.despesas ||= []);
      const d = args[0] || {};
      const rot = {pecas:'Compra de peças',boleto:'Boleto / fornecedor',prolabore:'Pró-labore',
        salario:'Salário e encargos',aluguel:'Aluguel',contas:'Água, luz, internet',
        imposto:'Imposto e taxa',ferramenta:'Ferramenta ou equipamento',
        marketing:'Marketing e anúncios',outro:'Outro'};
      if(!(d.descricao||'').trim()) return {ok:false,erro:'Diga o que é esse custo.'};
      if(!(+d.valor>0)) return {ok:false,erro:'O valor precisa ser maior que zero.'};
      const linha = {...d, valor:+d.valor, pago:!!d.pago,
        categoria_rotulo:rot[d.categoria]||d.categoria};
      if(args[1]){ Object.assign(D.find(x=>x.id==args[1])||{}, linha); return {ok:true,id:args[1]}; }
      linha.id = (M.seqD = (M.seqD||0) + 1);
      D.push(linha);
      return {ok:true, id:linha.id};
    }
    case 'despesa_pagar': {
      const d = (M.despesas||[]).find(x=>x.id==args[0]); if(d) d.pago = !!args[1];
      return {ok:true};
    }
    case 'documento_resumo': {
      const vis = M.itens.filter(i => args[0] ? i.quantidade > 0 : true);
      return {ok:true, pecas:vis.length,
        unidades:vis.reduce((s,i)=>s+(+i.quantidade||0),0),
        total:vis.reduce((s,i)=>s+(+i.custo||0)*(+i.quantidade||0),0),
        com_aplicacao:vis.filter(i=>(i.aplicacoes||[]).length).length,
        sem_custo:vis.filter(i=>!+i.custo).length, estimados:0,
        categorias:M.cats.map(c=>({id:c.id,nome:c.nome,
          itens:M.itens.filter(i=>i.categoria_id==c.id).length})),
        amostra:vis.slice(0,8).map(i=>({codigo:i.codigo, nome:i.nome,
          custo:+i.custo||0, quantidade:i.quantidade,
          aplicacoes:(i.aplicacoes||[]).map(a=>[a.brand,a.model,a.version]
            .filter(Boolean).join(' ')).join(String.fromCharCode(10))}))};
    }
    case 'documento_gerar':
      return {ok:true, arquivo:'exportacoes/estoque.' + args[0],
              pecas:M.itens.length, pasta:'exportacoes'};
    case 'despesa_excluir':
      M.despesas = (M.despesas||[]).filter(x=>x.id!=args[0]); return {ok:true};
    case 'vault_status': return {ok:true, configurado:true, aberto:M.aberto};
    case 'vault_abrir': return {ok:false, erro:'Cofre indisponível fora do app.'};
    case 'chaves_listar': return {ok:true, chaves:[]};
    case 'sync_status': return {ok:true, sync:(M.sync ||= {ativo:false, configurado:false,
      url:'', na_fila:0, pendencias:0, catalogo_fila:0, exclusoes_fila:0,
      catalogo_total:M.itens.length,
      ultimo_catalogo:null, ultima_sync:null, dispositivo:'pc-navegador'})};
    case 'sync_configurar':
      M.sync = {...(M.sync||{}), url:args[0], ativo:!!args[2], configurado:!!args[2],
                na_fila:0, pendencias:2, ultima_sync:agora()};
      return {ok:true, ativo:!!args[2]};
    case 'sync_agora': return {ok:true, houve:true};
    case 'sync_conferir':
      M.sync = {...(M.sync||{}), ultima_conferencia: agora(), pendencias:2};
      return {ok:true, conferidos:387, quantos_faltam:2, faltando:['7898134044563','P144486']};
    case 'incompletos': return {ok:true, unidades_paradas:73,
      categorias:[{slug:'pastilhas',nome:'Freios > Pastilhas'},{slug:'lampadas',nome:'Iluminacao > Lampadas'}],
      com_ean:[{id:901,codigo:'3276424302014',ean:'3276424302014',codigo_peca:'',nome:'',preco:0,quantidade:40,categoria:'Sem categoria',categoria_slug:''}],
      sem_ean:[{id:902,codigo:'68205766AA',ean:'',codigo_peca:'68205766AA',nome:'',preco:0,quantidade:8,categoria:'Sem categoria',categoria_slug:''}]};
    case 'item_completar': return {ok:true};
    case 'abrir_busca': return {ok:false, erro:'Busca só funciona dentro do app.'};
    case 'venda_bipar': {
      const it = M.itens.find(i => i.codigo === args[0]);
      return it ? {ok:true, achou:true, item:comCat(it)} : {ok:true, achou:false, codigo:args[0]};
    }
    case 'venda_confirmar': {
      const linhas = args[0] || [];
      const v = linhas.map(l => {
        const it = M.itens.find(i => i.id == l.id) || {nome:'?', preco:0, codigo:''};
        it.quantidade = Math.max(0, (it.quantidade||0) - l.quantidade);
        return {nome:it.nome, codigo:it.codigo, quantidade:l.quantidade,
                preco:it.preco, valor:(it.preco||0)*l.quantidade, restam:it.quantidade};
      });
      return {ok:true, vendidos:v, total:v.reduce((s,x)=>s+x.valor,0),
              pecas:v.reduce((s,x)=>s+x.quantidade,0), avisos:[]};
    }
    case 'baixa_motivos': return {ok:true, motivos:{
      venda:[{chave:'balcao',rotulo:'Venda no balcao'},{chave:'whatsapp',rotulo:'Venda por WhatsApp / telefone'},
             {chave:'entrega',rotulo:'Venda com entrega'},{chave:'outra',rotulo:'Outra venda'}],
      ajuste:[{chave:'contagem',rotulo:'Correcao de contagem'},{chave:'perda',rotulo:'Perda, quebra ou extravio'},
              {chave:'devolucao',rotulo:'Devolvida ao fornecedor'},{chave:'garantia',rotulo:'Trocada em garantia'},
              {chave:'interno',rotulo:'Uso interno da oficina'},{chave:'outro',rotulo:'Outro motivo'}]}};
    case 'baixa_bipar': return mock('venda_bipar', args);
    case 'baixa_confirmar': {
      const d = args[0] || {}, venda = d.tipo === 'venda';
      const linhas = (d.itens||[]).map(l => {
        const it = M.itens.find(i => i.id == l.id) || {nome:'?', preco:0, codigo:''};
        const qtd = l.quantidade, saiu = Math.min(qtd, it.quantidade||0);
        it.quantidade = Math.max(0, (it.quantidade||0) - qtd);
        const preco = venda ? (l.preco != null ? +l.preco : it.preco||0) : null;
        return {item_id:it.id, nome:it.nome, codigo:it.codigo, quantidade:qtd, saiu,
                restam:it.quantidade, preco, valor: venda ? preco*qtd : null};
      });
      const subtotal = linhas.reduce((s,l)=>s+(l.valor||0),0);
      const desconto = venda ? Math.min(+d.desconto||0, subtotal) : 0;
      const b = {ok:true, baixa_id:(M.baixas ||= []).length+1, tipo:d.tipo, motivo:d.motivo,
                 motivo_rotulo:d.motivo, quando:agora(), linhas, subtotal, desconto,
                 total:subtotal-desconto, pecas:linhas.reduce((s,l)=>s+l.quantidade,0), avisos:[]};
      M.baixas.unshift({...b, origem:'aba', itens:linhas.length, cancelada:0, criado_em:b.quando});
      return b;
    }
    case 'baixas_resumo': {
      const vazio = {valor:0,desconto:0,vendas:0,ticket:0,pecas_venda:0,pecas_ajuste:0,sem_valor:0};
      const soma = (M.baixas||[]).filter(b=>b.tipo==='venda').reduce((a,b)=>({
        ...a, valor:a.valor+b.total, vendas:a.vendas+1, pecas_venda:a.pecas_venda+b.pecas}), vazio);
      soma.ticket = soma.vendas ? soma.valor/soma.vendas : 0;
      return {ok:true, resumo:{hoje:soma, semana:soma, mes:soma, top:[],
              rotulos:{hoje:'Hoje',semana:'7 dias',mes:'30 dias'}}};
    }
    case 'baixas_listar': return {ok:true, baixas:(M.baixas||[]).map(b=>({...b, motivo_rotulo:b.motivo||''}))};
    case 'baixa_detalhe': {
      const b = (M.baixas||[]).find(x=>x.baixa_id==args[0]);
      return b ? {ok:true, baixa:{...b, motivo_rotulo:b.motivo||'', itens:b.linhas.map(l=>({
        nome:l.nome, codigo:l.codigo, delta:-l.saiu, saldo:l.restam, valor_total:l.valor}))}}
               : {ok:false, erro:'baixa nao encontrada'};
    }
    case 'baixa_estornar': return {ok:true, devolvidas:0};
    case 'admin_entrar': return {ok:true, sem_senha:true};
    case 'checklist_pendentes': return {ok:true,
      pendentes:M.itens.filter(i => !(M.conferidas||[]).some(c => c.id === i.id)).map(comCat),
      conferidas:(M.conferidas||[]),
      resumo:{total:M.itens.length, revisadas:(M.conferidas||[]).length, hoje:(M.conferidas||[]).length,
              pendentes:M.itens.length}};
    case 'checklist_bipar': {
      const it=M.itens.find(i=>i.codigo===args[0]);
      if(!it) return {ok:true, achou:false, codigo:args[0], ean_valido:false};
      return {ok:true, achou:true, item:{...comCat(it), vendas:{unidades:0,vezes:0,dias:30},
        compras:[], custo_medio:null, margem:null, margem_pct:null, revisado:false,
        resumo:{total:M.itens.length, revisadas:0, pendentes:M.itens.length}}};
    }
    case 'checklist_confirmar': {
      const it = M.itens.find(i => i.id == args[0]);
      const contada = args[1] === '' || args[1] == null ? it.quantidade : +args[1];
      const ajuste = contada - it.quantidade;
      it.quantidade = contada;
      (M.conferidas ||= []).unshift({...comCat(it), ajuste, revisado_em:agora()});
      return {ok:true, ajuste, conferidas:M.conferidas,
        resumo:{total:M.itens.length, revisadas:M.conferidas.length, hoje:M.conferidas.length,
                pendentes:M.itens.length - M.conferidas.length}};
    }
    case 'checklist_reabrir': {
      M.conferidas = (M.conferidas||[]).filter(c => c.id != args[0]);
      return {ok:true, conferidas:M.conferidas,
        resumo:{total:M.itens.length, revisadas:M.conferidas.length, hoje:M.conferidas.length,
                pendentes:M.itens.length - M.conferidas.length}};
    }
    case 'compra_registrar': return {ok:true, compras:[], custo_medio:0};
    case 'lotes_listar': return {ok:true, lotes:[]};
    case 'escolher_imagem': return {ok:false, erro:'só funciona dentro do app'};
    case 'foto_enviar': return {ok:false, erro:'só funciona dentro do app'};
    case 'versao_atual': return {ok:true, versao:'3.2.0', compilado:false};
    case 'atualizacao_verificar': return {ok:true, versao:'3.2.0', tem_atualizacao:false, compilado:false};
    case 'atualizacao_instalar': return {ok:false, erro:'só funciona no aplicativo compilado'};
    case 'categoria_sugerir': return {ok:true, slug:'pastilhas', nome:'Freios > Pastilhas'};
    case 'sync_pendencias': return {ok:true, pendencias:[
      {codigo:'7898134044563', nome:'Reservatório de água', quantidade:10, preco:0},
      {codigo:'P144486', nome:'Filtro de ar PEUGEOT 1444.86', quantidade:11, preco:40}]};
    case 'veiculo_opcoes': return {ok:true, marcas:{
      'Fiat':['Argo','Palio','Strada','Uno'], 'Volkswagen':['Fox','Gol','Polo','Saveiro'],
      'Chevrolet':['Corsa','Onix','Prisma'], 'Honda':['Civic','Fit']}};
    case 'veiculo_buscar': {
      const [marca, modelo, ano, motor, modo] = args;
      const base = [
        {id:1, codigo:'7798001693392', nome:'Filtro de Ar Cabine Wega FAP 2214', categoria:'Arrefecimento > Filtros de Cabine',
         foto:'', quantidade:2, minimo:0, serve:marca+' '+modelo+' 1.0 G3 a G6 (2002-2015)', preco:45, custo:30, custo_estimado:true},
        {id:2, codigo:'7893390202399', nome:'Filtro de Óleo Tecfil PSL560', categoria:'Motor > Filtros de Oleo',
         foto:'', quantidade:0, minimo:0, serve:marca+' '+modelo+' 1.0/1.6 (1997 em diante)', preco:32.9, custo:21.5, custo_estimado:false},
        {id:3, codigo:'7891342006217', nome:'Pastilha de Freio Cobreq N-448', categoria:'Freios > Pastilhas',
         foto:'', quantidade:1, minimo:0, serve:marca+' '+modelo+' (2005-2015)', preco:0, custo:0, custo_estimado:false}];
      const lista = base.map(b => { const o = {...b}; if(modo === 'adm') delete o.preco; else { delete o.custo; delete o.custo_estimado; } return o; });
      return {ok:true, certas:lista, total:lista.length, sem_ano:[lista[0]], total_sem_ano:1, marca};
    }
    case 'peca_ficha': {
      const [id, modo] = args;
      const item = {id, codigo:'7798001693392', ean:'', nome:'Filtro de Ar Cabine Wega FAP 2214',
        categoria:'Arrefecimento > Filtros de Cabine', foto:'', quantidade:2, minimo:0,
        descricao:'Filtro de cabine (ar-condicionado): retém poeira, pólen e fuligem do ar que entra no habitáculo.',
        ficha:'Dimensões 215 x 163 x 25 mm\nSem carvão ativado'};
      if(modo === 'adm'){ item.custo = 30; item.custo_estimado = true; } else item.preco = 45;
      return {ok:true, item};
    }
    case 'item_atualizar': return {ok:true};
    case 'peca_textos_salvar': return {ok:true};
    default: return {ok:false, erro:'Sem backend: '+metodo};
  }
}

/* ---------------------------------------------------------------- utilidades */
const $  = s => document.querySelector(s);
const $$ = s => [...document.querySelectorAll(s)];
const esc = t => String(t ?? '').replace(/[&<>"']/g,
  c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const brl = v => (+v||0).toLocaleString('pt-BR',{style:'currency',currency:'BRL'});
const plural = (n,s,p) => n + ' ' + (n === 1 ? s : p);

let toastTimer;
function toast(msg, tipo=''){
  const t = $('#toast');
  t.textContent = msg;
  t.className = (tipo ? tipo + ' ' : '') + 'mostrar';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.className = t.className.replace('mostrar',''), 3000);
}
const abrirModal  = id => $('#'+id).classList.add('aberto');
const fecharModal = id => {
  $('#'+id).classList.remove('aberto');
  if(id === 'overlaySaida') responderSaida(null);
};

document.addEventListener('click', e => {
  const alvo = e.target.closest('[data-fechar]');
  if(alvo) fecharModal(alvo.dataset.fechar);
  const ov = e.target.classList && e.target.classList.contains('overlay') ? e.target : null;
  if(ov){ ov.classList.remove('aberto'); if(ov.id === 'overlaySaida') responderSaida(null); }
});

function confirmar(titulo, texto, aoConfirmar, rotulo = 'Excluir'){
  $('#confTitulo').textContent = titulo;
  $('#confTexto').textContent = texto;
  const btn = $('#confSim');
  const novo = btn.cloneNode(true);
  novo.textContent = rotulo;
  btn.parentNode.replaceChild(novo, btn);
  novo.addEventListener('click', async () => { fecharModal('overlayConfirma'); await aoConfirmar(); });
  abrirModal('overlayConfirma');
}

/* Venda ou ajuste: a pergunta de toda saida de estoque.
   Devolve 'venda', 'ajuste' ou null (desistiu). Fechar a janela de qualquer
   jeito resolve a promessa -- pergunta sem resposta travaria quem esperou. */
let saidaResolver = null;

function perguntarSaida(texto, obsVenda){
  $('#saidaTexto').textContent = texto;
  $('#saidaVendaObs').textContent = obsVenda || 'Entra no faturamento pelo preço da peça.';
  abrirModal('overlaySaida');
  return new Promise(resolve => { saidaResolver = resolve; });
}

function responderSaida(escolha){
  const resolver = saidaResolver;
  saidaResolver = null;
  $('#overlaySaida').classList.remove('aberto');
  if(resolver) resolver(escolha);
}

$('#saidaVenda')?.addEventListener('click',  () => responderSaida('venda'));
$('#saidaAjuste')?.addEventListener('click', () => responderSaida('ajuste'));

function copiar(texto){
  const ta = document.createElement('textarea');
  ta.value = texto; document.body.appendChild(ta);
  ta.select(); document.execCommand('copy'); ta.remove();
  toast('Copiado para a área de transferência.', 'ok');
}

const icoOlho    = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M2 12s3.5-6.5 10-6.5S22 12 22 12s-3.5 6.5-10 6.5S2 12 2 12Z"/><circle cx="12" cy="12" r="2.6"/></svg>';
const icoOlhoOff = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 3l18 18"/><path d="M10.6 5.8A9.8 9.8 0 0 1 12 5.5c6.5 0 10 6.5 10 6.5a17 17 0 0 1-3 3.7M6.4 6.9A16.7 16.7 0 0 0 2 12s3.5 6.5 10 6.5c1.6 0 3-.4 4.3-1"/><path d="M9.9 9.9a2.6 2.6 0 0 0 3.7 3.7"/></svg>';
const icoCopiar  = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="12" height="12" rx="2"/><path d="M5 15V5a2 2 0 0 1 2-2h10"/></svg>';
const icoLixo    = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M4 7h16M10 11v6m4-6v6M6 7l1 13a1 1 0 0 0 1 1h8a1 1 0 0 0 1-1l1-13M9 7V4h6v3"/></svg>';
const icoLapis   = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>';

/* ---------------------------------------------------------------- som */
let ctxAudio = null;
function beep(tipo){
  if(!cfg.som) return;
  try{
    ctxAudio = ctxAudio || new (window.AudioContext || window.webkitAudioContext)();
    if(ctxAudio.state === 'suspended') ctxAudio.resume();
    const seq = {ok:[[900,.07]], alerta:[[760,.07],[760,.09]], erro:[[240,.20]]}[tipo] || [[900,.07]];
    let t = ctxAudio.currentTime + .01;
    seq.forEach(([f,d]) => {
      const o = ctxAudio.createOscillator(), g = ctxAudio.createGain();
      o.type = 'triangle'; o.frequency.value = f;
      g.gain.setValueAtTime(.0001, t);
      g.gain.exponentialRampToValueAtTime(.16, t + .01);
      g.gain.exponentialRampToValueAtTime(.0001, t + d);
      o.connect(g); g.connect(ctxAudio.destination);
      o.start(t); o.stop(t + d + .02);
      t += d + .045;
    });
  }catch(_){}
}

/* ==========================================================================
   BIPADOR GLOBAL
   Um leitor de código de barras se comporta como um teclado: digita muito
   rápido e termina com Enter. Capturamos isso em QUALQUER tela do app, sem
   depender de onde o cursor está.
   ========================================================================== */
const Scanner = (() => {
  const MIN_LEN  = 6;    // códigos menores que isso são ignorados
  const GAP_MAX  = 90;   // ms máximos entre duas teclas da mesma leitura
  const MS_TECLA = 60;   // ritmo do leitor: gente digitando é bem mais devagar
  const CONFIRMA = 4;    // nesta tecla já dá pra ter certeza que é o leitor
  const MS_BLOQ  = 35;   // ritmo que só um leitor mantém — a partir daí bloqueia
  const MS_SOLTA = 450;  // rajada sem Enter neste tempo: devolve tudo pro campo

  /* reg = as teclas da rajada atual: {ch, gap (ms desde a anterior), bloq} */
  let reg = [], tPrev = 0, snap = null, bloqueando = false, timer = null;

  const texto = (a, b) => reg.slice(a, b).map(r => r.ch).join('');

  function guardar(){
    const el = document.activeElement;
    if(!el || (el.tagName !== 'INPUT' && el.tagName !== 'TEXTAREA')){ snap = null; return; }
    const valor = el.value || '';
    let ini = null, fim = null;
    try{ ini = el.selectionStart; fim = el.selectionEnd; }catch(_){}
    if(typeof ini !== 'number' || typeof fim !== 'number'){ ini = fim = valor.length; }
    snap = {el, valor, ini, fim};
  }

  /* Reescreve o campo como se só o `texto` tivesse sido digitado nele.
     O evento 'input' é obrigatório: as telas guardam o que você digita num
     modelo em memória — sem ele o campo limpa mas o dado sujo continua lá. */
  function repor(texto){
    if(!snap) return;
    const {el, valor, ini, fim} = snap;
    snap = null;
    try{ el.value = valor.slice(0, ini) + texto + valor.slice(fim); }catch(_){}
    const caret = ini + texto.length;
    try{ el.setSelectionRange(caret, caret); }catch(_){}
    el.dispatchEvent(new Event('input', {bubbles: true}));
  }

  /* Rajada que não virou leitura: devolve pro campo tudo que foi bloqueado. */
  function soltar(){
    clearTimeout(timer);
    if(bloqueando) repor(texto(0)); else snap = null;
    reg = []; bloqueando = false;
  }

  /* Onde a leitura começa: o maior trecho final em ritmo de leitor. Assim,
     se o leitor disparar logo depois de você digitar, o que você escreveu
     não entra no código nem o código apaga o que você escreveu. */
  function inicioDaLeitura(){
    let k = reg.length - 1;
    while(k > 0 && reg[k].gap <= MS_TECLA) k--;
    return k;
  }

  document.addEventListener('keydown', e => {
    const t = performance.now();

    if(e.key === 'Enter' || e.key === 'Tab'){
      clearTimeout(timer);
      const k = inicioDaLeitura(), codigo = texto(k), bloqueava = bloqueando;
      const ehLeitura = codigo.length >= MIN_LEN && (t - tPrev) <= GAP_MAX;
      const antes = texto(0, k), tudo = texto(0);
      reg = []; bloqueando = false; tPrev = t;

      if(ehLeitura){
        e.preventDefault(); e.stopPropagation();
        repor(antes);                  // o campo fica como estava antes da bipada
        rotearLeitura(codigo);
      }else if(bloqueava){
        repor(tudo);                   // era gente digitando: nada se perde
      }else{
        snap = null;
      }
      return;
    }

    if(e.ctrlKey || e.altKey || e.metaKey){ soltar(); return; }
    if(e.key.length !== 1){ if(bloqueando) soltar(); return; }

    const gap = reg.length ? t - tPrev : Infinity;
    if(gap > GAP_MAX){ reg = []; bloqueando = false; guardar(); }
    reg.push({ch: e.key, gap: reg.length ? gap : Infinity, bloq: false});
    tPrev = t;

    // ritmo de leitor confirmado: daqui pra frente as teclas nem chegam no campo
    if(!bloqueando && reg.length >= CONFIRMA
       && reg.slice(-(CONFIRMA - 1)).every(r => r.gap <= MS_BLOQ)){
      bloqueando = true;
    }
    if(bloqueando){
      e.preventDefault(); e.stopPropagation();
      reg[reg.length - 1].bloq = true;
    }

    clearTimeout(timer);
    timer = setTimeout(soltar, MS_SOLTA);
  }, true);

  return { recente: () => performance.now() - tPrev < 200 };
})();

function rotearLeitura(codigo){
  /* A porta de entrada engole a leitura: ninguém escolheu um modo ainda. */
  if(!$('#porta').hidden) return;

  /* No modo vendedor a leitura só tem um destino possível — e é isso que
     torna a tela simples: não há para onde a peça ir errado. */
  if(!$('#venda').hidden){
    if($('#overlayRecibo').classList.contains('aberto')) return;
    /* Bipou com a busca por carro aberta: a intenção é vender. Fecha a busca
       para a peça não entrar na lista escondida atrás dela. */
    if(!$('#vendaBuscaPainel').hidden) fecharBuscaVenda();
    else if($('#overlayPeca').classList.contains('aberto')) fecharPeca();
    vendaAdicionar(codigo);
    return;
  }

  /* Na aba Checklist a leitura vai pra conferencia, nao pro popup: quem esta
     ali tem a peca na mao e quer o retrato completo dela. */
  if(abaAtual === 'checklist' && !$$('.overlay.aberto').length){ chkBipar(codigo); return; }

  /* Na aba Baixas a leitura entra na lista da baixa. Abrir o popup no meio de
     uma baixa faria a pessoa fechar um modal por peca. */
  if(abaAtual === 'baixa-nova' && !$$('.overlay.aberto').length){ bxAdicionar(codigo); return; }

  const consultaAberta = $('#overlayConsulta').classList.contains('aberto');
  const outroModal = $$('.overlay.aberto').some(o => o.id !== 'overlayConsulta');
  if(outroModal) return;                              // deploy / edição em andamento

  if(abaAtual === 'bipagem' && !consultaAberta) adicionarBip(codigo);
  else abrirConsultor(codigo);
}

/* ==========================================================================
   POPUP CONSULTOR
   ========================================================================== */
let consultaAtual = null;

async function abrirConsultor(codigo){
  const caixa = $('#consultorCaixa');
  caixa.innerHTML = `<div class="consultor-vazio"><p>Consultando <span class="mono">${esc(codigo)}</span>…</p></div>`;
  abrirModal('overlayConsulta');

  const r = await api('consultar_codigo', codigo);
  if(!r.ok){ beep('erro'); caixa.innerHTML = vazioConsultor(codigo, r.erro); return; }
  consultaAtual = r;

  if(!r.encontrado){ beep('erro'); caixa.innerHTML = vazioConsultor(codigo); return; }

  const minimo = i => (+i.minimo > 0 ? +i.minimo : r.estoque_minimo);
  const critico = r.itens.some(i => +i.quantidade <= 0);
  const baixo   = !critico && r.itens.some(i => +i.quantidade <= minimo(i));
  beep(critico ? 'erro' : baixo ? 'alerta' : 'ok');

  const selo = critico
    ? '<span class="selo-estado selo-perigo">Sem estoque</span>'
    : baixo ? '<span class="selo-estado selo-alerta">Acabando</span>'
            : '<span class="selo-estado selo-ok">Em estoque</span>';

  const principal = r.itens.slice().sort((a,b) => b.quantidade - a.quantidade)[0];
  const nome = r.itens.map(i => i.nome).find(n => (n||'').trim()) || 'Sem nome cadastrado';
  const precos = [...new Set(r.itens.map(i => +i.preco || 0).filter(p => p > 0))];
  const precoTxt = precos.length === 0 ? '—'
    : precos.length === 1 ? brl(precos[0]) : brl(Math.min(...precos)) + '+';

  const vClasse = critico ? 'perigo' : baixo ? 'alerta' : '';

  const varios = r.itens.length > 1;
  const locais = varios ? `
    <div class="consultor-locais">
      ${r.itens.map(i => `
        <div class="lin">
          <span>${esc(i.categoria)}</span>
          <span style="display:flex;align-items:center;gap:10px">
            <b class="mono">${i.quantidade} un.</b>
            <button class="btn-mini menos" data-ajuste="-1" data-perguntar="1" data-item="${i.id}" title="Tirar 1 do estoque">−</button>
            <button class="btn-mini mais" data-ajuste="1" data-item="${i.id}" title="Dar entrada de 1">+</button>
          </span>
        </div>`).join('')}
    </div>` : '';

  const hist = r.historico && r.historico.length ? `
    <div class="mini-hist">
      <div class="t">Últimos movimentos</div>
      ${r.historico.map(m => `
        <div class="h">
          <span>${esc(m.motivo || '—')}</span>
          <span style="display:flex;gap:12px">
            <span class="d ${m.delta > 0 ? 'mais' : m.delta < 0 ? 'menos' : ''}">${m.delta > 0 ? '+' : ''}${m.delta}</span>
            <span class="mono">${esc(m.criado_em || '')}</span>
          </span>
        </div>`).join('')}
    </div>` : '';

  caixa.innerHTML = `
    <div class="consultor-topo">
      <div>
        <span class="etiqueta">Código bipado</span>
        <span class="cod-lido">${esc(r.codigo)}</span>
      </div>
      ${selo}
    </div>

    <div class="consultor-corpo">
      <div class="consultor-nome">${esc(nome)}</div>
      <div class="consultor-cat">
        ${varios
          ? `<span class="chip">${plural(r.itens.length,'categoria','categorias')}</span>`
          : `<span class="chip">${esc(principal.categoria)}</span>`}
      </div>

      <div class="consultor-metricas">
        <div class="metrica">
          <div class="r">Em estoque</div>
          <div class="v ${vClasse}">${r.total_unidades}</div>
          <div class="obs">${r.total_unidades === 1 ? 'unidade' : 'unidades'}</div>
        </div>
        <div class="metrica">
          <div class="r">Preço</div>
          <div class="v laranja" style="font-size:21px">${precoTxt}</div>
          <div class="obs">por unidade</div>
        </div>
        <div class="metrica">
          <div class="r">Total</div>
          <div class="v" style="font-size:21px">${brl(r.valor_total)}</div>
          <div class="obs">em estoque</div>
        </div>
      </div>

      ${locais}
      ${hist}
    </div>

    <div class="consultor-acoes">
      ${varios ? '' : `
        <button class="btn btn-laranja"   data-ajuste="-1" data-tipo="venda"  data-item="${principal.id}">− 1 vendi</button>
        <button class="btn btn-borda"  data-ajuste="-1" data-tipo="ajuste" data-item="${principal.id}">− 1 sumiu</button>
        <button class="btn btn-ok"     data-ajuste="1"  data-item="${principal.id}">+ 1 entrou</button>`}
      <button class="btn btn-borda" data-editar="${principal.id}">Editar</button>
      <button class="btn btn-laranja"  data-fechar="overlayConsulta">Fechar</button>
    </div>

    <div class="consultor-dica">Esc fecha · bipe outra peça para trocar a consulta</div>`;
}

function vazioConsultor(codigo, erro){
  return `
    <div class="consultor-topo">
      <div>
        <span class="etiqueta">Código bipado</span>
        <span class="cod-lido">${esc(codigo)}</span>
      </div>
      <span class="selo-estado selo-alerta">Não cadastrado</span>
    </div>
    <div class="consultor-vazio">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 9v4"/><path d="M12 17h.01"/><path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0Z"/></svg>
      <h4>${erro ? 'Não deu para consultar' : 'Peça não cadastrada'}</h4>
      <p>${erro ? esc(erro) : 'Esse código ainda não está no estoque. Quer cadastrar agora?'}</p>
    </div>
    <div class="consultor-acoes">
      ${erro ? '' : `<button class="btn btn-laranja" data-cadastrar="${esc(codigo)}">Cadastrar agora</button>`}
      <button class="btn btn-borda" data-fechar="overlayConsulta">Fechar</button>
    </div>`;
}

/* ações dentro do popup */
$('#consultorCaixa').addEventListener('click', async e => {
  const aj = e.target.closest('[data-ajuste]');
  if(aj){
    /* Dois botoes de saida, nao um: "vendi" e dinheiro, "sumiu" e conserto de
       contagem. Sem essa escolha aqui, todo -1 rapido virava faturamento. */
    let tipo = aj.dataset.tipo || (+aj.dataset.ajuste > 0 ? 'entrada' : 'ajuste');
    /* Linha de categoria nao tem espaco para dois botoes de saida, entao o
       unico "-" pergunta antes em vez de decidir pelo dono da loja. */
    if(aj.dataset.perguntar){
      const nome = consultaAtual && consultaAtual.codigo ? consultaAtual.codigo : 'esta peça';
      tipo = await perguntarSaida('Tirar 1 unidade de ' + nome + ' do estoque.');
      if(!tipo) return;
    }
    const motivos = {venda: 'saída (venda)', ajuste: 'acerto de estoque no bipador',
                     entrada: 'entrada rápida'};
    const r = await api('item_ajustar', +aj.dataset.item, +aj.dataset.ajuste,
                        motivos[tipo], tipo);
    if(!r.ok) return toast(r.erro, 'erro');
    toast(tipo === 'venda' ? 'Venda de ' + brl(r.valor || 0) + ' registrada. Restam ' + r.quantidade + '.'
        : tipo === 'ajuste' ? 'Acerto registrado (não é venda). Restam ' + r.quantidade + '.'
                            : 'Entrada registrada. Agora são ' + r.quantidade + '.', 'ok');
    abrirConsultor(consultaAtual.codigo);
    recarregarTelaAtual();
    return;
  }
  const ed = e.target.closest('[data-editar]');
  if(ed){ fecharModal('overlayConsulta'); abrirEdicaoItem(+ed.dataset.editar); return; }

  const cad = e.target.closest('[data-cadastrar]');
  if(cad){
    fecharModal('overlayConsulta');
    irPara('estoque','bipagem');
    adicionarBip(cad.dataset.cadastrar);
  }
});

document.addEventListener('keydown', e => {
  if(!$('#overlayConsulta').classList.contains('aberto')) return;
  if(e.key === 'Escape'){ fecharModal('overlayConsulta'); return; }
  if(Scanner.recente()) return;                     // não confundir com uma leitura
  if(e.key === '-' || e.key === '+' || e.key === '='){
    const alvo = $('#consultorCaixa').querySelector(
      `[data-ajuste="${e.key === '-' ? '-1' : '1'}"]`);
    if(alvo){ e.preventDefault(); alvo.click(); }
  }
});

/* ==========================================================================
   NAVEGAÇÃO
   ========================================================================== */
/* Três áreas, e só elas. O app inteiro é sobre peça, dinheiro que entra e
   dinheiro que sai -- e tudo que existia antes cabe em uma das três.

   O que não é área de trabalho (ajustes, senhas, sincronização) saiu da
   navegação e virou a engrenagem no canto: deixar "Senhas" no mesmo nível de
   "Cadastrar peças" dizia que as duas são escolhas do mesmo tamanho, e não
   são -- uma se usa toda hora, a outra três vezes por ano. */
const SECOES = {
  estoque: {abas:[
    {id:'inicio',         rotulo:'Visão geral'},
    {id:'bipagem',        rotulo:'Cadastrar peças'},
    {id:'categorias',     rotulo:'Categorias'},
    {id:'consulta',       rotulo:'Buscar peça'},
    {id:'carro',          rotulo:'Por carro'},
    {id:'checklist',      rotulo:'Checklist'},
    {id:'completar-ean',  rotulo:'A completar'},
    {id:'completar-sem',  rotulo:'Sem EAN'},
    {id:'movimentos',     rotulo:'Movimentos'}]},

  entradas: {abas:[
    {id:'entradas',        rotulo:'Caixa'},
    {id:'baixa-nova',      rotulo:'Registrar venda'},
    {id:'baixa-historico', rotulo:'Vendas e ajustes'}]},

  saidas: {abas:[
    {id:'saidas',          rotulo:'Custos'}]},

  doc: {abas:[
    {id:'doc',             rotulo:'Documento'}]},

  /* Fora das três: chega pela engrenagem, não pelo topo. */
  config: {abas:[
    {id:'ajustes',         rotulo:'Ajustes'},
    {id:'cofre',           rotulo:'Senhas e chaves'}]},
};
let secaoAtual = 'estoque', abaAtual = 'inicio';

/* Pendência por aba. Antes era uma bolha na barra lateral; agora mora na aba
   a que pertence, que é onde a pessoa vai clicar de qualquer jeito. */
const BOLHAS = {};

function marcarBolha(aba, quantas){
  BOLHAS[aba] = +quantas || 0;
  if(SECOES[secaoAtual]?.abas.some(a => a.id === aba)) pintarAbas();
}

function pintarAbas(){
  const cont = $('#abas');
  cont.innerHTML = '';
  SECOES[secaoAtual].abas.forEach(a => {
    const el = document.createElement('div');
    el.className = 'aba' + (a.id === abaAtual ? ' ativa' : '');
    el.dataset.aba = a.id;
    el.innerHTML = esc(a.rotulo) +
      (BOLHAS[a.id] ? `<span class="aba-bolha">${BOLHAS[a.id]}</span>` : '');
    el.onclick = () => irPara(secaoAtual, a.id);
    cont.appendChild(el);
  });
}

function irPara(secao, aba){
  secaoAtual = secao;
  abaAtual = aba || SECOES[secao].abas[0].id;

  $$('.area').forEach(n => n.classList.toggle('ativa', n.dataset.area === secao));
  $('#btnEngrenagem')?.classList.toggle('ativo', secao === 'config');

  pintarAbas();
  /* "605 peças · 2803 unidades" é informação de estoque; no caixa e nas
     contas a pagar ela só ocupa o canto dizendo nada. */
  if(secao !== 'estoque') $('#headerInfo').textContent = '';
  $$('.tela').forEach(t => t.classList.toggle('ativa', t.id === 'tela-' + abaAtual));
  recarregarTelaAtual();
}

function recarregarTelaAtual(){
  if(abaAtual === 'inicio')     carregarDashboard();
  if(abaAtual === 'bipagem')    { renderBip(); setTimeout(() => $('#bipInput').focus(), 60); }
  if(abaAtual === 'categorias') carregarCategorias();
  if(abaAtual === 'consulta')   { $('#buscaConsulta').focus(); consultar(); }
  if(abaAtual === 'carro')      abrirBuscaAdmin();
  if(abaAtual === 'movimentos') carregarMovimentos();
  if(abaAtual === 'cofre')      carregarCofre();
  if(abaAtual === 'ajustes')    carregarAjustes();
  if(abaAtual.startsWith('completar')) carregarCompletar();
  if(abaAtual === 'checklist'){ carregarChecklist(); setTimeout(() => $('#chkInput')?.focus(), 60); }
  if(abaAtual === 'baixa-nova'){ bxTrocarTipo(bxTipo); setTimeout(() => $('#bxInput')?.focus(), 60); }
  if(abaAtual === 'baixa-historico') carregarBaixas();
  if(abaAtual === 'entradas')   carregarEntradas();
  if(abaAtual === 'saidas')     carregarSaidas();
  if(abaAtual === 'doc')        carregarDoc();
}

$$('.area').forEach(n => n.addEventListener('click', () => irPara(n.dataset.area)));
$('#btnEngrenagem')?.addEventListener('click', () => irPara('config'));

/* ==========================================================================
   INÍCIO
   ========================================================================== */
async function carregarDashboard(){
  carregarAtencao();
  const d = await api('dashboard');
  if(!d.ok) return toast(d.erro, 'erro');
  cfg.minimo = d.estoque_minimo;

  $('#dTotal').textContent      = d.total;
  $('#dUnidades').textContent   = d.unidades;
  $('#dCategorias').textContent = d.categorias_qtd;
  $('#dValor').textContent      = brl(d.valor);
  $('#headerInfo').textContent  = plural(d.total,'peça','peças') + ' · ' + plural(d.unidades,'unidade','unidades');

  $('#avisoDuplicados').innerHTML = d.duplicados ? `
    <div class="painel" style="border-color:var(--alerta-borda);margin-bottom:22px">
      <div style="padding:15px 18px;display:flex;gap:14px;align-items:center;flex-wrap:wrap">
        <span class="selo-estado selo-alerta">Atenção</span>
        <span style="flex:1;min-width:260px;font-size:13px">
          ${plural(d.duplicados,'código está','códigos estão')} gravados em linhas repetidas
          na mesma categoria (do jeito antigo do app). Dá para juntar tudo somando as quantidades.
        </span>
        <button class="btn btn-laranja btn-p" onclick="irPara('config','ajustes')">Resolver</button>
      </div>
    </div>` : '';

  const baixos = d.baixos || [];
  $('#painelBaixos').style.display = baixos.length ? 'block' : 'none';
  $('#dBaixosQtd').textContent = plural(baixos.length,'peça','peças');
  $('#tbodyBaixos').innerHTML = baixos.map(i => `
    <tr>
      <td>${esc(i.nome || '—')}</td>
      <td class="num">${esc(i.codigo)}</td>
      <td>${esc(i.categoria)}</td>
      <td><span class="selo-estado ${+i.quantidade <= 0 ? 'selo-perigo' : 'selo-alerta'}">${i.quantidade} un.</span></td>
      <td style="text-align:right"><button class="icone-btn" title="Editar" data-editar-item="${i.id}">${icoLapis}</button></td>
    </tr>`).join('');

  $('#dRecentes').innerHTML = d.recentes.length
    ? d.recentes.map(i => `<li title="${esc(i.nome || i.codigo)}"><span>${esc(i.nome || i.codigo)}</span>
        <span class="cod">${esc(i.categoria)} · ${i.quantidade} un.</span></li>`).join('')
    : '<div class="vazio">Nada cadastrado ainda.</div>';

  $('#dCatsLista').innerHTML = d.categorias.length
    ? d.categorias.map(c => `<li title="${esc(c.nome)}"><span>${esc(c.nome)}</span>
        <span class="cod">${plural(c.itens,'item','itens')}</span></li>`).join('')
    : '<div class="vazio">Nenhuma categoria ainda.</div>';
}

/* Faturamento e lucro bruto dos tres periodos.
   O lucro e ESPERADO de propósito: sai do custo que a peça tinha na hora da
   venda, e venda antiga (ou peça de custo estimado) usa o custo de hoje. O
   painel diz quando isso aconteceu em vez de fingir certeza. */
function pintarCaixa(C){
  const painel = $('#painelCaixa');
  if(!C || !C.hoje){ painel.style.display = 'none'; return; }
  painel.style.display = 'block';

  const periodos = [['hoje', 'Hoje'], ['semana', 'Últimos 7 dias'], ['mes', 'Últimos 30 dias']];
  $('#caixaGrade').innerHTML = periodos.map(([chave, rot]) => {
    const p = C[chave] || {};
    const fat = +p.valor || 0;
    const lucro = +p.lucro || 0;
    const magro = fat > 0 && (p.margem || 0) < 0.15;
    return `
      <div class="caixa-bloco" data-periodo="${chave}" title="Ver as vendas uma por uma">
        <div class="caixa-rot">${rot}</div>
        <div class="caixa-valor ${fat ? '' : 'zero'}">${brl(fat)}</div>
        ${fat ? `<div class="caixa-lucro ${magro ? 'magro' : ''}">${brl(lucro)}
            <span>de lucro bruto esperado (${Math.round((p.margem || 0) * 100)}%)</span></div>` : ''}
        <div class="caixa-obs">${
          fat || p.vendas
            ? plural(p.vendas || 0, 'venda', 'vendas') + ' · ' +
              plural(p.pecas_venda || 0, 'peça', 'peças')
            : 'nenhuma venda registrada'}${
          p.pecas_ajuste ? ' · ' + p.pecas_ajuste + ' em ajuste' : ''}</div>
      </div>`;
  }).join('');

  /* Dois furos possíveis no lucro, e cada um merece uma frase diferente:
     peça vendida sem custo nenhum no cadastro, e venda que não trouxe preço. */
  const M = C.mes || {};
  const notas = [];
  if(M.pecas_sem_custo)
    notas.push(`<b>${plural(M.pecas_sem_custo, 'unidade vendida sem valor de compra',
                            'unidades vendidas sem valor de compra')} nos últimos 30 dias</b>
      O lucro delas aparece inteiro, como se a peça tivesse custado zero. Preencha o valor
      de compra no cadastro para o número ficar certo.`);
  if(M.sem_valor)
    notas.push(`<b>${plural(M.sem_valor, 'unidade saiu sem preço', 'unidades saíram sem preço')}
      nos últimos 30 dias</b>
      Venda feita no site, em outro computador ou antes desta versão: o preço cobrado não veio
      junto, então ela não entra no faturamento acima.`);
  $('#caixaNota').innerHTML = notas.map(n => `<div class="caixa-nota"><span class="ico-aviso">${ICO.aviso}</span><div>${n}</div></div>`).join('');
}

$('#caixaGrade').addEventListener('click', e => {
  if(e.target.closest('[data-periodo]')) irPara('entradas', 'baixa-historico');
});

$('#tbodyBaixos').addEventListener('click', e => {
  const b = e.target.closest('[data-editar-item]');
  if(b) abrirEdicaoItem(+b.dataset.editarItem);
});

/* ==========================================================================
   DOC — o estoque inteiro num arquivo
   ==========================================================================
   O app mostra uma peça por vez, ou uma categoria por vez. Isso resolve o
   balcão e não resolve a mesa: conferir inventário, mandar para o contador,
   levar ao fornecedor o que precisa repor. */
let docEscopo = 'todas', docCategoria = '';

async function carregarDoc(){
  const r = await api('documento_resumo', docEscopo === 'estoque', docCategoria || null);
  if(!r.ok) return toast(r.erro, 'erro');

  $('#docPecas').textContent       = r.pecas;
  $('#docUnidades').textContent    = plural(r.unidades, 'unidade no total', 'unidades no total');
  $('#docTotal').textContent       = brl(r.total);
  $('#docTotalObs').textContent    = r.estimados
    ? `${r.estimados} com valor de compra estimado` : 'pelo valor de compra';
  $('#docAplicacoes').textContent  = r.com_aplicacao;
  $('#docAplicacoesObs').textContent = r.pecas
    ? Math.round((r.com_aplicacao / r.pecas) * 100) + '% das peças' : '—';
  $('#docSemCusto').textContent    = r.sem_custo;
  $('#docSemCustoObs').textContent = r.sem_custo
    ? 'entram com R$ 0,00' : 'todas têm valor';

  /* O select só é remontado quando muda de verdade: refazer a cada pintura
     perderia a escolha de quem acabou de escolher. */
  const sel = $('#docCategoria');
  if(sel.dataset.pronto !== '1'){
    sel.innerHTML = '<option value="">Todas as categorias</option>' +
      (r.categorias || []).map(c =>
        `<option value="${c.id}">${esc(c.nome)} (${c.itens})</option>`).join('');
    sel.dataset.pronto = '1';
  }
  $('#docSelo').textContent = docCategoria
    ? (sel.options[sel.selectedIndex]?.text || 'uma categoria')
    : (docEscopo === 'estoque' ? 'só peças com estoque' : 'todas as peças');

  $('#tbodyDoc').innerHTML = (r.amostra || []).map(d => `
    <tr>
      <td class="num">${esc(d.codigo)}</td>
      <td>${esc(d.nome || '(sem nome)')}</td>
      <td class="num">${d.custo ? brl(d.custo) : '—'}</td>
      <td class="num">${d.quantidade}</td>
      <td class="ap">${d.aplicacoes
        ? esc(d.aplicacoes).replace(/\n/g, '<br>') : '—'}</td>
    </tr>`).join('') ||
    '<tr><td colspan="5" style="color:var(--fg-tenue)">Nenhuma peça com esses filtros.</td></tr>';
}

$('#docEscopo')?.addEventListener('click', e => {
  const o = e.target.closest('.opcao');
  if(!o) return;
  docEscopo = o.dataset.e;
  $$('#docEscopo .opcao').forEach(x => x.classList.toggle('sel', x === o));
  carregarDoc();
});

$('#docCategoria')?.addEventListener('change', e => {
  docCategoria = e.target.value;
  carregarDoc();
});

async function baixarDoc(formato){
  $('#docFeito').hidden = true;
  const r = await api('documento_gerar', formato, docEscopo === 'estoque', docCategoria || null);
  if(!r.ok) return toast(r.erro, 'erro');
  const nome = String(r.arquivo).split(/[\\/]/).pop();
  $('#docFeito').hidden = false;
  $('#docFeito').innerHTML =
    `✓ ${plural(r.pecas, 'peça', 'peças')} em <b>${esc(nome)}</b> · <a id="docAbrir">abrir a pasta</a>`;
  $('#docAbrir').onclick = () => api('abrir_pasta', r.pasta);
  toast('Documento gerado.', 'ok');
}

$('#btnDocXlsx')?.addEventListener('click', () => baixarDoc('xlsx'));
$('#btnDocCsv')?.addEventListener('click', () => baixarDoc('csv'));

/* ==========================================================================
   ENTRADAS — o dinheiro que entra
   ========================================================================== */
async function carregarEntradas(){
  const d = await api('dashboard');
  if(!d.ok) return toast(d.erro, 'erro');
  pintarCaixa(d.caixa);

  const C = d.caixa || {};
  const top = (C.top || []).slice(0, 8);
  $('#enTop').innerHTML = top.length
    ? top.map(t => `<li title="${esc(t.nome)}"><span>${esc(t.nome)}</span>
        <span class="cod">${t.unidades} un · ${brl(t.valor)}</span></li>`).join('')
    : '<div class="vazio">Nenhuma venda nos últimos 30 dias.</div>';

  const r = await api('baixas_listar', 30, 'venda', 8);
  const vendas = (r.ok && r.baixas) ? r.baixas : [];
  $('#enUltimas').innerHTML = vendas.length
    ? vendas.map(b => `<li title="${esc(b.motivo_rotulo)}">
        <span>${esc(b.criado_em || '')}${b.dispositivo ? ' · outro computador' : ''}</span>
        <span class="cod" style="color:var(--laranja)">${brl(b.total)}</span></li>`).join('')
    : '<div class="vazio">Nenhuma venda registrada ainda.</div>';
}

/* ==========================================================================
   SAÍDAS — o dinheiro que sai
   ==========================================================================
   Não é peça saindo da prateleira: isso é estoque. Aqui é boleto, compra no
   fornecedor, pró-labore, aluguel. É o lado da conta que faltava para
   "faturei 20 mil" querer dizer alguma coisa. */
let dsFiltro = '', dsCategorias = [], dsEditando = null;

async function carregarSaidas(){
  const r = await api('despesas_listar', dsFiltro, 300);
  if(!r.ok) return toast(r.erro, 'erro');
  dsCategorias = r.categorias || [];
  const R = r.resumo || {};

  $('#dsPagar').textContent    = brl(R.mes_a_pagar || 0);
  $('#dsPago').textContent     = brl(R.mes_pago || 0);
  $('#dsSemana').textContent   = brl(R.semana || 0);
  $('#dsAtrasado').textContent = brl(R.atrasado || 0);
  $('#dsAtrasado').className   = 'valor' + (R.atrasado > 0 ? ' perigo' : '');
  /* O cartão inteiro muda de cor quando há conta vencida: comparar dois tons
     de vermelho a meio metro de distância não é sinal, é teste de vista. */
  $('#dsAtrasado').closest('.card').classList.toggle('alarme', (R.atrasado || 0) > 0);
  $('#dsPago').className       = 'valor' + (R.mes_pago > 0 ? ' ok' : '');

  const total = R.mes_total || 0;
  const pago = R.mes_pago || 0;
  $('#dsPagarObs').innerHTML = total
    ? `de ${brl(total)} no mês
       <div class="ds-barra"><i style="width:${Math.round((pago / total) * 100)}%"></i></div>`
    : 'nada lançado neste mês';
  $('#dsPagoObs').textContent = total
    ? Math.round((pago / total) * 100) + '% do mês já quitado' : '—';
  $('#dsSemanaObs').textContent = R.semana_quantas
    ? plural(R.semana_quantas, 'conta', 'contas') : 'nada vencendo';
  $('#dsAtrasadoObs').textContent = R.atrasadas
    ? plural(R.atrasadas, 'conta venceu', 'contas venceram') : 'nada em atraso';

  const lista = r.despesas || [];
  $('#dsContador').textContent = plural(lista.length, 'lançamento', 'lançamentos');
  $('#dsVazio').style.display = lista.length ? 'none' : 'block';
  const hoje = new Date().toISOString().slice(0, 10);

  $('#tbodyDespesas').innerHTML = lista.map(d => {
    const atrasada = !d.pago && d.vencimento && d.vencimento < hoje;
    const sit = d.pago ? ['pago', 'pago'] : atrasada ? ['atrasado', 'atrasado'] : ['aberto', 'a pagar'];
    return `
    <tr class="${d.pago ? 'ds-linha-paga' : ''}" data-d="${d.id}">
      <td><span class="ds-venc ${atrasada ? 'atrasado' : ''}">${esc(dataCurta(d.vencimento))}</span></td>
      <td>${esc(d.descricao)}${d.observacao
        ? `<div style="color:var(--fg-tenue);font-size:12px">${esc(d.observacao)}</div>` : ''}</td>
      <td style="color:var(--fg-fraco)">${esc(d.categoria_rotulo)}</td>
      <td class="num" style="color:${d.pago ? 'var(--fg-tenue)' : 'var(--laranja)'}">${brl(d.valor)}</td>
      <td><span class="ds-sit ${sit[0]}">${sit[1]}</span></td>
      <td style="text-align:right;white-space:nowrap">
        <button class="btn btn-borda btn-p" data-pagar="${d.id}" data-para="${d.pago ? 0 : 1}">${
          d.pago ? 'Reabrir' : 'Paguei'}</button>
        <button class="icone-btn" title="Editar" data-editar-despesa="${d.id}">${icoLapis}</button>
      </td>
    </tr>`;
  }).join('');

  const cats = R.por_categoria || [];
  $('#dsPainelCategorias').style.display = cats.length ? 'block' : 'none';
  $('#dsCategorias').innerHTML = cats.map(c => `
    <li><span>${esc(c.rotulo)}</span>
        <span class="cod">${plural(c.quantas, 'conta', 'contas')} · ${brl(c.valor)}</span></li>`).join('');
}

/* '2026-10-08' -> '08/10'. A tabela mostra o dia e o mês; o ano só aparece
   quando não é este, que é quando ele diz alguma coisa. */
function dataCurta(iso){
  if(!iso) return 'sem data';
  const [a, m, d] = String(iso).split('-');
  if(!d) return iso;
  const ano = new Date().getFullYear();
  return `${d}/${m}` + (+a === ano ? '' : '/' + a);
}

$('#dsFiltro')?.addEventListener('click', e => {
  const o = e.target.closest('.opcao');
  if(!o) return;
  dsFiltro = o.dataset.f;
  $$('#dsFiltro .opcao').forEach(x => x.classList.toggle('sel', x === o));
  carregarSaidas();
});

$('#tbodyDespesas')?.addEventListener('click', async e => {
  const pg = e.target.closest('[data-pagar]');
  if(pg){
    const r = await api('despesa_pagar', +pg.dataset.pagar, pg.dataset.para === '1');
    if(!r.ok) return toast(r.erro, 'erro');
    carregarSaidas();
    return;
  }
  const ed = e.target.closest('[data-editar-despesa]');
  if(ed) abrirDespesa(+ed.dataset.editarDespesa);
});

$('#btnNovaDespesa')?.addEventListener('click', () => abrirDespesa(null));

async function abrirDespesa(id){
  dsEditando = null;
  $('#dsCategoria').innerHTML = dsCategorias
    .map(c => `<option value="${c.chave}">${esc(c.rotulo)}</option>`).join('');

  if(id){
    const r = await api('despesas_listar', '', 300);
    const d = (r.despesas || []).find(x => x.id === id);
    if(!d) return toast('Lançamento não encontrado.', 'erro');
    dsEditando = d;
    $('#dsTitulo').textContent  = 'Editar custo';
    $('#dsDescricao').value     = d.descricao || '';
    $('#dsCategoria').value     = d.categoria || 'outro';
    $('#dsValor').value         = d.valor || '';
    $('#dsVencimento').value    = d.vencimento || '';
    $('#dsPagoSel').value       = d.pago ? '1' : '0';
    $('#dsObservacao').value    = d.observacao || '';
  }else{
    $('#dsTitulo').textContent  = 'Lançar custo';
    $('#dsDescricao').value     = '';
    $('#dsCategoria').value     = 'pecas';
    $('#dsValor').value         = '';
    /* Vencimento já em hoje: a maioria dos lançamentos é de algo que
       acabou de acontecer, e corrigir a data é mais rápido que digitá-la. */
    $('#dsVencimento').value    = new Date().toISOString().slice(0, 10);
    $('#dsPagoSel').value       = '0';
    $('#dsObservacao').value    = '';
  }
  $('#btnExcluirDespesa').hidden = !id;
  abrirModal('overlayDespesa');
  setTimeout(() => $('#dsDescricao').focus(), 60);
}

$('#btnSalvarDespesa')?.addEventListener('click', async () => {
  const dados = {
    descricao:  $('#dsDescricao').value,
    categoria:  $('#dsCategoria').value,
    valor:      $('#dsValor').value,
    vencimento: $('#dsVencimento').value,
    pago:       $('#dsPagoSel').value === '1',
    observacao: $('#dsObservacao').value,
  };
  const r = await api('despesa_salvar', dados, dsEditando ? dsEditando.id : null);
  if(!r.ok) return toast(r.erro, 'erro');
  fecharModal('overlayDespesa');
  toast(dsEditando ? 'Custo atualizado.' : 'Custo lançado.', 'ok');
  carregarSaidas();
});

$('#btnExcluirDespesa')?.addEventListener('click', () => {
  if(!dsEditando) return;
  confirmar('Excluir lançamento', `Apagar "${dsEditando.descricao}" dos custos?`, async () => {
    const r = await api('despesa_excluir', dsEditando.id);
    if(!r.ok) return toast(r.erro, 'erro');
    fecharModal('overlayDespesa');
    toast('Lançamento apagado.', 'ok');
    carregarSaidas();
  });
});

/* ==========================================================================
   CADASTRO (BIPAGEM)
   ========================================================================== */
let bipItens = [];   // [{codigo, nome, custo, quantidade}] — na ordem bipada

/* ---- preço calculado, espelho do Python -------------------------------
   Ninguém digita preço: digita-se o valor de COMPRA e saem dois preços, o da
   loja e o do Mercado Livre. Quem grava é sempre o Python (compras.py); isto
   aqui existe só para a tela mostrar o número enquanto a pessoa digita, sem
   ida e volta a cada tecla. Os parâmetros vêm do Python no início (verdade
   única lá), e estes valores são só o fallback da primeira pintura. */
let PRECOS = {
  margem: 0.25, imposto: 0, custos_fixos: 0, frete: 0,
  taxas: {pix: 0, debito: 0.0137, credito_vista: 0.0315, credito_12x: 0.124},
  forma_tabela: 'credito_vista', arredondamento: 0.10,
  ml: {comissao: {classico: 0.14, premium: 0.19}, plano: 'classico', limite_tarifa: 79},
};

const numOu = (v, padrao=0) => {
  const n = +String(v == null ? '' : v).replace(',', '.');
  return isNaN(n) ? padrao : n;
};

function arredondaPreco(v){
  const passo = PRECOS.arredondamento > 0 ? PRECOS.arredondamento : 0.01;
  return Math.round(Math.ceil(+(v / passo).toFixed(6)) * passo * 100) / 100;
}

function sobraLoja(forma){
  const f = forma || PRECOS.forma_tabela || 'credito_vista';
  return 1 - PRECOS.margem - PRECOS.imposto - PRECOS.custos_fixos - PRECOS.frete
           - (PRECOS.taxas[f] || 0);
}

function sobraMl(plano){
  const p = plano || PRECOS.ml.plano || 'classico';
  return 1 - PRECOS.margem - PRECOS.imposto - PRECOS.custos_fixos - PRECOS.frete
           - (PRECOS.ml.comissao[p] || 0);
}

/* Preço de balcão. Divisão, não multiplicação: custo × 1,25 daria 20% de
   margem, não 25%, e ainda antes da maquininha. */
function vendaDe(custo, forma){
  const c = numOu(custo);
  const sobra = sobraLoja(forma);
  return c > 0 && sobra > 0 ? arredondaPreco(c / sobra) : 0;
}

/* Preço no Mercado Livre. null = a tarifa fixa do anúncio ainda não foi
   preenchida, e sem ela o preço sairia menor do que precisa. */
function vendaMl(custo, tarifa, plano){
  const c = numOu(custo);
  if(c <= 0) return 0;
  if(tarifa === null || tarifa === undefined || String(tarifa).trim() === '') return null;
  const sobra = sobraMl(plano);
  if(sobra <= 0) return null;
  const limite = PRECOS.ml.limite_tarifa || 79;
  const comTarifa = arredondaPreco((c + numOu(tarifa)) / sobra);
  return comTarifa < limite ? comTarifa : Math.max(limite, arredondaPreco(c / sobra));
}

/* A margem que sobra de verdade, depois das taxas do canal. */
function margemLoja(preco, custo, forma){
  const p = numOu(preco), c = numOu(custo);
  if(p <= 0) return null;
  const f = forma || PRECOS.forma_tabela || 'credito_vista';
  const liquido = p * (1 - PRECOS.imposto - PRECOS.custos_fixos - PRECOS.frete - (PRECOS.taxas[f] || 0));
  return (liquido - c) / p;
}

function margemMl(preco, custo, tarifa, plano){
  const p = numOu(preco), c = numOu(custo);
  if(p <= 0) return null;
  const pl = plano || PRECOS.ml.plano || 'classico';
  const fixa = p < (PRECOS.ml.limite_tarifa || 79) ? numOu(tarifa) : 0;
  const liquido = p * (1 - PRECOS.imposto - PRECOS.custos_fixos - PRECOS.frete
                         - (PRECOS.ml.comissao[pl] || 0)) - fixa;
  return (liquido - c) / p;
}

const pct = v => (v === null || v === undefined) ? '—' : (v * 100).toFixed(1).replace('.', ',') + '%';

/* ---- guarda-preço -------------------------------------------------------
   Se o leitor disparar com o cursor dentro do campo de preço, o código de
   barras tentaria entrar ali. Preço de peça não passa de seis dígitos antes
   da vírgula, então um código de barras nunca é aceito como preço. */
const PRECO_MAX = 999999.99;

function precoValido(v){
  const txt = String(v == null ? '' : v).trim();
  if(txt === '') return true;
  if(txt.replace(/[^0-9]/g, '').length > 8) return false;
  const n = +txt.replace(',', '.');
  return !isNaN(n) && n >= 0 && n <= PRECO_MAX;
}

let avisoPrecoEm = 0;
function avisarPreco(){
  const t = Date.now();
  if(t - avisoPrecoEm < 2500) return;   // não repete o aviso a cada tecla
  avisoPrecoEm = t;
  toast('Isso não parece um preço (o limite é ' + brl(PRECO_MAX) + '). Campo mantido como estava.', 'erro');
}

/* Guarda e devolve o cursor quando a tabela é redesenhada depois de uma bipada,
   pra você não perder o campo que estava editando. */
function focoDaTabela(tb){
  const el = document.activeElement;
  if(!el || !tb.contains(el) || !el.dataset || !el.dataset.campo) return null;
  let ini = null;
  try{ ini = el.selectionStart; }catch(_){}
  return {idx: el.dataset.idx, campo: el.dataset.campo, ini};
}

function devolverFocoDaTabela(tb, f){
  if(!f) return;
  const el = tb.querySelector('[data-idx="' + f.idx + '"][data-campo="' + f.campo + '"]');
  if(!el) return;
  el.focus();
  if(typeof f.ini === 'number'){ try{ el.setSelectionRange(f.ini, f.ini); }catch(_){} }
}

async function adicionarBip(codigo){
  codigo = String(codigo || '').trim();
  if(!codigo) return;

  const existente = bipItens.find(i => i.codigo === codigo);
  if(existente){
    existente.quantidade = (+existente.quantidade || 0) + 1;
    existente._flash = true;
    beep('ok');
    renderBip();
    return;
  }

  const novo = {codigo, nome:'', custo:'', quantidade:1, _flash:true};
  bipItens.push(novo);
  renderBip();
  beep('ok');

  // se a peça já existe no banco, já traz nome e valor de compra prontos.
  // Custo estimado NÃO vem: ele é um chute, e o campo em branco é o convite
  // para digitar o valor real desta compra.
  const r = await api('consultar_codigo', codigo);
  if(r.ok && r.encontrado){
    const ref = r.itens.map(i => i.nome).find(n => (n||'').trim());
    const custo = r.itens.filter(i => !+i.custo_estimado).map(i => +i.custo || 0).find(p => p > 0);
    let mudou = false;
    if(ref && !novo.nome){ novo.nome = ref; mudou = true; }
    if(custo && !novo.custo){ novo.custo = custo; mudou = true; }
    if(mudou){
      renderBip();
      toast('Já cadastrada: "' + ref + '" · ' + r.total_unidades + ' un. em estoque', 'ok');
    }
  }
}

$('#bipInput').addEventListener('keydown', e => {
  if(e.key !== 'Enter') return;
  const codigo = $('#bipInput').value.trim();
  $('#bipInput').value = '';
  if(codigo) adicionarBip(codigo);
});

function renderBip(){
  const tb = $('#tbodyBip');
  const foco = focoDaTabela(tb);
  tb.innerHTML = bipItens.map((i, idx) => `
    <tr class="${i._flash ? 'flash' : ''}">
      <td class="ordem">${idx + 1}</td>
      <td class="num">${esc(i.codigo)}</td>
      <td><input value="${esc(i.nome)}" placeholder="Nome da peça" data-campo="nome" data-idx="${idx}"></td>
      <td style="width:132px"><input type="number" min="0" step="0.01" class="mono"
            value="${esc(i.custo)}" placeholder="0,00" data-campo="custo" data-idx="${idx}"></td>
      <td class="num" style="width:110px" data-venda="${idx}">${vendaDe(i.custo) ? brl(vendaDe(i.custo)) : '—'}</td>
      <td style="width:92px"><input type="number" min="1" class="mono"
            value="${esc(i.quantidade)}" data-campo="quantidade" data-idx="${idx}"></td>
      <td style="text-align:right"><button class="icone-btn perigo" title="Remover"
            data-remover="${idx}">${icoLixo}</button></td>
    </tr>`).join('');
  bipItens.forEach(i => delete i._flash);

  const unidades = bipItens.reduce((s, i) => s + (+i.quantidade || 0), 0);
  $('#bipContador').textContent = plural(bipItens.length,'código','códigos');
  $('#bipResumo').textContent = bipItens.length
    ? plural(bipItens.length,'código','códigos') + ' · ' + plural(unidades,'unidade','unidades') : '';
  $('#vazioBip').style.display = bipItens.length ? 'none' : 'block';
  devolverFocoDaTabela(tb, foco);
}

$('#tbodyBip').addEventListener('input', e => {
  const el = e.target.closest('[data-campo]');
  if(!el) return;
  const item = bipItens[+el.dataset.idx];
  if(!item) return;
  if(el.dataset.campo === 'custo' && !precoValido(el.value)){
    el.value = (item.custo === '' || item.custo == null) ? '' : item.custo;
    avisarPreco();
    return;
  }
  item[el.dataset.campo] = el.value;
  if(el.dataset.campo === 'custo'){
    const v = $('#tbodyBip').querySelector('[data-venda="' + el.dataset.idx + '"]');
    if(v) v.textContent = vendaDe(el.value) ? brl(vendaDe(el.value)) : '—';
  }
  if(el.dataset.campo === 'quantidade'){
    const unidades = bipItens.reduce((s, i) => s + (+i.quantidade || 0), 0);
    $('#bipResumo').textContent = plural(bipItens.length,'código','códigos') + ' · ' + plural(unidades,'unidade','unidades');
  }
});
$('#tbodyBip').addEventListener('click', e => {
  const b = e.target.closest('[data-remover]');
  if(!b) return;
  bipItens.splice(+b.dataset.remover, 1);
  renderBip();
  $('#bipInput').focus();
});

$('#btnBipLimpar').addEventListener('click', () => {
  if(!bipItens.length) return;
  confirmar('Limpar cadastro', 'Descartar todos os códigos bipados que ainda não foram salvos?',
    async () => { bipItens = []; renderBip(); $('#bipInput').focus(); }, 'Limpar');
});

/* ---- deploy ---- */
let deployModo = 'nova';

$('#opNova').addEventListener('click', () => modoDeploy('nova'));
$('#opExistente').addEventListener('click', () => modoDeploy('existente'));

$('#btnDeploy').addEventListener('click', async () => {
  if(!bipItens.length) return toast('Bipe pelo menos um código antes do deploy.', 'erro');
  const r = await api('bip_categorias');
  const cats = r.ok ? r.categorias : [];
  $('#deploySelect').innerHTML = cats.map(c =>
    `<option value="${c.id}">${esc(c.nome)} (${c.itens} itens)</option>`).join('');
  modoDeploy(cats.length ? deployModo : 'nova', !cats.length);
  const unidades = bipItens.reduce((s, i) => s + (+i.quantidade || 0), 0);
  $('#deployResumo').textContent =
    'Você vai salvar ' + plural(bipItens.length,'código','códigos') + ' (' +
    plural(unidades,'unidade','unidades') + '). Códigos que já existirem na categoria têm a quantidade somada.';
  abrirModal('overlayDeploy');
  if(deployModo === 'nova') setTimeout(() => $('#deployNome').focus(), 60);
});

function modoDeploy(m, semCategorias){
  deployModo = m;
  $('#opNova').classList.toggle('sel', m === 'nova');
  $('#opExistente').classList.toggle('sel', m === 'existente');
  $('#opExistente').style.display = semCategorias ? 'none' : 'block';
  $('#deployNovaWrap').style.display = m === 'nova' ? 'flex' : 'none';
  $('#deployExistenteWrap').style.display = m === 'existente' ? 'flex' : 'none';
}

$('#btnConfirmarDeploy').addEventListener('click', async () => {
  const dados = {itens: bipItens.map(i => ({
    codigo: i.codigo, nome: i.nome, custo: i.custo === '' ? null : +i.custo,
    quantidade: Math.max(1, +i.quantidade || 1)
  }))};
  if(deployModo === 'nova') dados.nome_nova = $('#deployNome').value;
  else dados.categoria_id = $('#deploySelect').value;

  const r = await api('bip_deploy', dados);
  if(!r.ok) return toast(r.erro, 'erro');
  fecharModal('overlayDeploy');

  const partes = [];
  if(r.novos)   partes.push(plural(r.novos,'peça nova','peças novas'));
  if(r.somados) partes.push(plural(r.somados,'peça somada','peças somadas') + ' ao que já existia');
  toast('Deploy feito: ' + (partes.join(' e ') || plural(r.salvos,'peça salva','peças salvas')) + '.', 'ok');

  bipItens = [];
  $('#deployNome').value = '';
  renderBip();
  $('#bipInput').focus();
});

/* ==========================================================================
   CATEGORIAS
   ========================================================================== */
let categoriaAberta = null;

/* A hierarquia mora no NOME: "Motor > Filtros de Óleo". O banco guarda uma
   linha por folha, sem coluna de mãe -- e isso basta, porque o nome veio do
   site, que é quem define a árvore. Montar a mãe aqui custa um split e evita
   uma migração que não resolveria nada. */
let catArvore = [], catAberta = null, catBusca = '';

async function carregarCategorias(){
  const r = await api('bip_categorias');
  if(!r.ok) return;
  catArvore = montarArvore(r.categorias || []);
  pintarCategorias();
}

function montarArvore(cats){
  const maes = new Map();
  cats.forEach(c => {
    const partes = String(c.nome || '').split('>').map(x => x.trim()).filter(Boolean);
    const mae = partes[0] || 'Sem categoria';
    const resto = partes.slice(1).join(' > ');
    if(!maes.has(mae))
      maes.set(mae, {nome:mae, itens:0, unidades:0, valor:0, filhas:[], propria:null});
    const m = maes.get(mae);
    const no = {...c, rotulo: resto || mae};
    /* "Motor" sem sufixo é a própria mãe guardando peça; ela vira um bloco à
       parte no segundo nível, porque somar as peças dela nas filhas esconderia
       que existem peças soltas fora de qualquer subcategoria. */
    if(resto) m.filhas.push(no); else m.propria = no;
    m.itens    += +c.itens || 0;
    m.unidades += +c.unidades || 0;
    m.valor    += +c.valor || 0;
  });
  return [...maes.values()].sort((a, b) => a.nome.localeCompare(b.nome, 'pt'));
}

const semAcento = t => String(t || '').toLowerCase()
  .normalize('NFD').replace(/[\u0300-\u036f]/g, '');

function blocoCategoria(o){
  const {nome, sub, itens, unidades, valor, abre, cat} = o;
  return `
    <div class="cat-bloco" ${abre}>
      <div class="cat-bloco-nome">${esc(nome)}</div>
      ${sub ? `<div class="cat-bloco-sub">${esc(sub)}</div>` : ''}
      <span class="cat-bloco-seta ${cat ? 'some' : ''}">›</span>
      ${cat ? `<span class="cat-bloco-acoes">
        <button class="icone-btn" title="Renomear" data-renomear="${cat.id}" data-nome="${esc(cat.nome)}">${icoLapis}</button>
        <button class="icone-btn perigo" title="Excluir categoria" data-excluir-cat="${cat.id}" data-nome="${esc(cat.nome)}">${icoLixo}</button>
      </span>` : ''}
      <div class="cat-bloco-num">
        <div><span class="n">${itens}</span><span class="r">${itens === 1 ? 'peça' : 'peças'}</span></div>
        <div><span class="n">${unidades}</span><span class="r">unidades</span></div>
        <div><span class="n laranja">${brl(valor)}</span><span class="r">em estoque</span></div>
      </div>
    </div>`;
}

function pintarCategorias(){
  const busca = semAcento(catBusca);
  const cx = $('#listaCategorias');
  $('#btnCatVoltar').hidden = !catAberta;

  if(!catAberta){
    $('#catCaminho').hidden = true;
    $('#catSub').textContent = 'Clique numa categoria para abrir o que tem dentro.';
    /* Na busca do primeiro nível a mãe aparece quando ELA ou qualquer filha
       casa com o texto: quem digita "pastilha" está procurando Freios. */
    const vis = catArvore.filter(m => !busca || semAcento(m.nome).includes(busca)
      || m.filhas.some(f => semAcento(f.rotulo).includes(busca)));
    cx.innerHTML = vis.map(m => blocoCategoria({
      nome: m.nome,
      sub: m.filhas.length
        ? plural(m.filhas.length, 'subcategoria', 'subcategorias')
        : 'sem subcategorias',
      itens: m.itens, unidades: m.unidades, valor: m.valor,
      abre: `data-mae="${esc(m.nome)}"`,
      // Mãe sem filhas é folha: abre a lista de peças direto, sem um
      // segundo nível com um bloco só dentro.
      cat: (!m.filhas.length && m.propria) ? m.propria : null,
    })).join('');
    $('#vazioCategorias').style.display = vis.length ? 'none' : 'block';
    $('#vazioCategorias').textContent = catArvore.length
      ? 'Nenhuma categoria com esse nome.'
      : 'Nenhuma categoria ainda. Faça seu primeiro deploy na aba Cadastrar.';
    return;
  }

  const m = catArvore.find(x => x.nome === catAberta);
  if(!m){ catAberta = null; return pintarCategorias(); }

  $('#catCaminho').hidden = false;
  $('#catCaminho').innerHTML = `Categorias · <b>${esc(m.nome)}</b>`;
  $('#catSub').textContent = 'Clique numa subcategoria para ver e editar as peças.';

  const blocos = [];
  if(m.propria && (!busca || semAcento(m.nome).includes(busca)))
    blocos.push({...m.propria, rotulo: 'Direto em ' + m.nome,
                 sub: 'peças sem subcategoria'});
  m.filhas
    .filter(f => !busca || semAcento(f.rotulo).includes(busca))
    .sort((a, b) => a.rotulo.localeCompare(b.rotulo, 'pt'))
    .forEach(f => blocos.push(f));

  cx.innerHTML = blocos.map(f => blocoCategoria({
    nome: f.rotulo, sub: f.sub || '',
    itens: f.itens || 0, unidades: f.unidades || 0, valor: f.valor || 0,
    abre: `data-ver="${f.id}" data-nome="${esc(f.nome)}"`,
    cat: f,
  })).join('');
  $('#vazioCategorias').style.display = blocos.length ? 'none' : 'block';
  $('#vazioCategorias').textContent = 'Nenhuma subcategoria com esse nome.';
}

$('#buscaCategoria')?.addEventListener('input', e => {
  catBusca = e.target.value;
  pintarCategorias();
});

$('#btnCatVoltar')?.addEventListener('click', () => {
  catAberta = null;
  catBusca = '';
  $('#buscaCategoria').value = '';
  pintarCategorias();
});

$('#listaCategorias').addEventListener('click', async e => {
  /* As ações vêm antes da abertura: o botão de renomear está DENTRO do bloco
     que abre, e sem esta ordem clicar no lápis abriria a lista também. */
  const ren = e.target.closest('[data-renomear]');
  const exc = e.target.closest('[data-excluir-cat]');

  if(!ren && !exc){
    const mae = e.target.closest('[data-mae]');
    if(mae){
      catAberta = mae.dataset.mae;
      catBusca = '';
      $('#buscaCategoria').value = '';
      return pintarCategorias();
    }
    const ver = e.target.closest('[data-ver]');
    if(ver) return verCategoria(+ver.dataset.ver, ver.dataset.nome);
  }

  if(ren){
    const nome = prompt('Novo nome da categoria:', ren.dataset.nome);
    if(nome === null) return;
    const r = await api('categoria_renomear', +ren.dataset.renomear, nome);
    if(!r.ok) return toast(r.erro, 'erro');
    toast('Categoria renomeada.', 'ok');
    carregarCategorias();
    return;
  }

  if(exc){
    confirmar('Excluir categoria',
      `Excluir "${exc.dataset.nome}" e TODAS as peças dentro dela? Elas saem também ` +
      'dos seus outros computadores. Essa ação não pode ser desfeita.',
      async () => {
        const r = await api('categoria_excluir', +exc.dataset.excluirCat);
        if(!r.ok) return toast(r.erro, 'erro');
        toast('Categoria excluída.', 'ok');
        carregarCategorias();
      });
  }
});

async function verCategoria(id, nome){
  const r = await api('bip_itens', id);
  if(!r.ok) return toast(r.erro, 'erro');
  categoriaAberta = {id, nome};
  $('#catTitulo').textContent = nome;
  $('#tbodyCatItens').innerHTML = r.itens.map(i => `
    <tr>
      <td class="ordem">${i.ordem}</td>
      <td class="num">${esc(i.codigo)}</td>
      <td>${esc(i.nome || '—')}</td>
      <td class="num">${brl(i.preco)}</td>
      <td class="num">${i.quantidade}</td>
      <td style="text-align:right"><button class="icone-btn" title="Editar" data-editar-item="${i.id}">${icoLapis}</button></td>
    </tr>`).join('');
  abrirModal('overlayCategoria');
}

$('#tbodyCatItens').addEventListener('click', e => {
  const b = e.target.closest('[data-editar-item]');
  if(b){ fecharModal('overlayCategoria'); abrirEdicaoItem(+b.dataset.editarItem); }
});

/* ---- edição de item ---- */
let itemEditando = null;

async function abrirEdicaoItem(id){
  const dados = await api('item_ler', id);
  const item = dados && dados.ok ? dados.item : null;
  if(!item) return toast((dados && dados.erro) || 'Não achei essa peça.', 'erro');

  itemEditando = item;
  $('#itemCodigo').textContent = item.codigo;
  $('#itemNome').value   = item.nome || '';
  $('#itemCusto').value  = +item.custo || '';
  $('#itemVenda').value  = brl(+item.preco || 0);
  $('#itemTarifa').value = item.tarifa_ml === null || item.tarifa_ml === undefined
    ? '' : +item.tarifa_ml;
  $('#itemCustoAviso').style.display = +item.custo_estimado ? 'block' : 'none';
  const nAp = +item.aplicacoes_qtd || 0;
  $('#itemAplicacoesTxt').textContent = nAp
    ? plural(nAp, 'carro cadastrado', 'carros cadastrados')
    : 'Em que carros serve';
  pintarPrecosItem();
  $('#itemQtd').value    = +item.quantidade || 0;
  $('#itemMinimo').value = +item.minimo || 0;
  abrirModal('overlayItem');
  setTimeout(() => $('#itemNome').focus(), 60);
}

/* Os dois preços da peça aberta, recalculados a cada tecla. Quem grava é o
   Python no Salvar; aqui é só o número aparecendo enquanto se digita. */
function pintarPrecosItem(){
  if(!itemEditando) return;
  const custoTxt  = $('#itemCusto').value;
  const tarifaTxt = $('#itemTarifa').value;
  // Custo igual ao guardado = preço guardado. Vale para a peça de custo
  // estimado, cujo preço antigo não pode andar um centavo só porque alguém
  // abriu e fechou a janela.
  const igual = Math.abs((+custoTxt || 0) - (+itemEditando.custo || 0)) <= 0.004;
  const custo = +String(custoTxt).replace(',', '.') || 0;
  const loja = (igual || custoTxt === '') ? (+itemEditando.preco || 0) : vendaDe(custoTxt);
  $('#itemVenda').value = brl(loja);

  const ml = vendaMl(custo, tarifaTxt === '' ? null : tarifaTxt);
  $('#itemVendaMl').value = ml === null ? 'preencher tarifa' : brl(ml);
  $('#itemVendaMl').style.opacity = ml === null ? '.55' : '.75';

  const notas = [];
  if(custo > 0 && loja > 0) notas.push('Loja: margem de ' + pct(margemLoja(loja, custo)));
  if(custo > 0 && ml !== null) notas.push('Mercado Livre: margem de ' + pct(margemMl(ml, custo, tarifaTxt)));
  if(ml !== null && ml >= (PRECOS.ml.limite_tarifa || 79)) notas.push('acima de R$ 79, o ML não cobra tarifa fixa');
  $('#itemPrecoNota').textContent = notas.join(' · ');
  $('#itemPrecoNota').style.display = notas.length ? 'block' : 'none';
}

$('#itemCusto').addEventListener('input', () => {
  const el = $('#itemCusto');
  if(!precoValido(el.value)){
    el.value = +((itemEditando && itemEditando.custo) || 0) || '';
    avisarPreco();
  }
  pintarPrecosItem();
});

$('#itemTarifa').addEventListener('input', () => {
  const el = $('#itemTarifa');
  if(!precoValido(el.value)){
    el.value = (itemEditando && itemEditando.tarifa_ml) || '';
    avisarPreco();
  }
  pintarPrecosItem();
});

$('#btnSalvarItem').addEventListener('click', async () => {
  if(!itemEditando) return;
  if(!precoValido($('#itemCusto').value)) return avisarPreco();
  if(!precoValido($('#itemTarifa').value)) return avisarPreco();

  /* Baixar a quantidade na mao e uma saida como qualquer outra. Antes disto
     ela virava "edicao manual" e nunca era venda, o que fazia o faturamento
     do dia ficar menor do que o caixa. */
  let saida = 'ajuste';
  const tirou = (+itemEditando.quantidade || 0) - (+$('#itemQtd').value || 0);
  if(tirou > 0){
    const preco = +itemEditando.preco || 0;
    saida = await perguntarSaida(
      `Você está tirando ${plural(tirou, 'unidade', 'unidades')} de ` +
      `"${itemEditando.nome || itemEditando.codigo}". Isso saiu vendido ou é acerto de contagem?`,
      preco > 0 ? `Entra no faturamento: ${tirou} × ${brl(preco)} = ${brl(preco * tirou)}.`
                : 'Esta peça não tem preço cadastrado, então entraria no faturamento como R$ 0,00.');
    if(!saida) return;
  }

  const r = await api('item_atualizar', itemEditando.id, $('#itemNome').value,
                      $('#itemCusto').value, $('#itemQtd').value, $('#itemMinimo').value,
                      $('#itemTarifa').value, saida);
  if(!r.ok) return toast(r.erro, 'erro');
  fecharModal('overlayItem');
  toast(r.venda
    ? `Venda de ${brl(r.venda.total)} registrada (${brl(r.venda.lucro)} de lucro bruto).`
    : 'Peça atualizada.', 'ok');
  recarregarTelaAtual();
});

/* ==========================================================================
   APLICAÇÕES — em que carros a peça serve
   ==========================================================================
   A lista vive na tela até o Salvar: digitar cinco carros e salvar cinco
   vezes seria cinco viagens ao banco e cinco chances de parar no meio. */
let apItem = null, apLista = [];

$('#btnAplicacoes').addEventListener('click', async () => {
  if(!itemEditando) return;
  apItem = itemEditando;
  const r = await api('aplicacoes_ler', apItem.id);
  if(!r.ok) return toast(r.erro, 'erro');
  apLista = (r.aplicacoes || []).map(a => ({
    brand: a.brand || '', model: a.model || '', version: a.version || '',
    year_start: a.year_start || '', year_end: a.year_end || '', notes: a.notes || '',
    oil_liters: a.oil_liters == null ? '' : String(a.oil_liters).replace('.', ','),
  }));
  $('#apPeca').textContent = (apItem.nome || apItem.codigo) + ' · ' + apItem.codigo;
  if(!apLista.length) apLista.push(apVazia());
  pintarAplicacoes();
  abrirModal('overlayAplicacoes');
  setTimeout(() => $('#apLista input')?.focus(), 60);
});

const apVazia = () => ({brand:'', model:'', version:'', year_start:'', year_end:'',
                        notes:'', oil_liters:''});

function pintarAplicacoes(){
  const campos = [
    ['brand', 'Chevrolet', ''], ['model', 'Vectra', ''], ['version', '1.8 8V', ''],
    ['year_start', '1998', 'num'], ['year_end', '2011', 'num'],
    ['oil_liters', '4,0', 'num'], ['notes', 'opcional', ''],
  ];
  $('#apLista').innerHTML = apLista.map((a, i) => `
    <div class="ap-linha" data-i="${i}">
      ${campos.map(([campo, dica, classe]) => `
        <input class="${classe}" data-campo="${campo}" placeholder="${dica}"
               value="${String(a[campo] ?? '').replace(/"/g, '&quot;')}">`).join('')}
      <button class="ap-remover" data-remover="${i}" title="Tirar esta linha">×</button>
    </div>`).join('');
  $('#apVazio').style.display = apLista.length ? 'none' : 'block';
}

$('#apLista').addEventListener('input', e => {
  const campo = e.target.dataset.campo;
  const linha = e.target.closest('[data-i]');
  if(!campo || !linha) return;
  apLista[+linha.dataset.i][campo] = e.target.value;
});

$('#apLista').addEventListener('click', e => {
  const b = e.target.closest('[data-remover]');
  if(!b) return;
  apLista.splice(+b.dataset.remover, 1);
  pintarAplicacoes();
});

$('#btnApAdicionar').addEventListener('click', () => {
  apLista.push(apVazia());
  pintarAplicacoes();
  const campos = $$('#apLista .ap-linha input');
  campos[campos.length - 7]?.focus();
});

$('#btnApSalvar').addEventListener('click', async () => {
  if(!apItem) return;
  const r = await api('aplicacoes_salvar', apItem.id, apLista);
  if(!r.ok) return toast(r.erro, 'erro');
  /* Linha sem marca nem modelo o Python descarta; recarregar deixa a tela
     mostrando o que foi mesmo guardado, em vez do que foi digitado. */
  apLista = (r.aplicacoes || []).map(a => ({...apVazia(), ...a,
    oil_liters: a.oil_liters == null ? '' : String(a.oil_liters).replace('.', ',')}));
  pintarAplicacoes();
  $('#itemAplicacoesTxt').textContent = r.quantas
    ? plural(r.quantas, 'carro cadastrado', 'carros cadastrados')
    : 'Em que carros serve';
  if(itemEditando && itemEditando.id === apItem.id) itemEditando.aplicacoes_qtd = r.quantas;
  fecharModal('overlayAplicacoes');
  toast(r.quantas
    ? `${plural(r.quantas, 'aplicação salva', 'aplicações salvas')}. Sobem para o site na sincronização.`
    : 'Aplicações apagadas.', 'ok');
});

$('#btnExcluirItem').addEventListener('click', () => {
  if(!itemEditando) return;
  confirmar('Excluir peça',
    `Excluir "${itemEditando.nome || itemEditando.codigo}" do estoque? ` +
    'Ela sai também dos seus outros computadores na próxima sincronização.',
    async () => {
      const r = await api('item_excluir', itemEditando.id);
      if(!r.ok) return toast(r.erro, 'erro');
      fecharModal('overlayItem');
      toast('Peça excluída.', 'ok');
      recarregarTelaAtual();
    });
});

/* ==========================================================================
   CONSULTA
   ========================================================================== */
let buscaTimer, resultadosBusca = [];

$('#buscaConsulta').addEventListener('input', () => {
  clearTimeout(buscaTimer);
  buscaTimer = setTimeout(consultar, 160);
});

async function consultar(){
  const termo = $('#buscaConsulta').value.trim();
  const tb = $('#tbodyConsulta');
  if(!termo){
    tb.innerHTML = '';
    $('#vazioConsulta').style.display = 'block';
    $('#vazioConsulta').textContent = 'Digite acima para buscar.';
    $('#painelDetalhe').style.display = 'none';
    return;
  }
  const r = await api('bip_buscar', termo);
  if(!r.ok) return toast(r.erro, 'erro');
  resultadosBusca = r.itens;
  tb.innerHTML = r.itens.map((i, idx) => `
    <tr style="cursor:pointer" data-detalhe="${idx}">
      <td class="num">${esc(i.codigo)}</td>
      <td>${esc(i.nome || '—')}</td>
      <td>${esc(i.categoria)}</td>
      <td class="num">${i.quantidade}</td>
    </tr>`).join('');
  $('#vazioConsulta').style.display = r.itens.length ? 'none' : 'block';
  $('#vazioConsulta').textContent = 'Nada encontrado para "' + termo + '".';
  if(!r.itens.length) $('#painelDetalhe').style.display = 'none';
}

$('#tbodyConsulta').addEventListener('click', e => {
  const tr = e.target.closest('[data-detalhe]');
  if(tr) verDetalhe(+tr.dataset.detalhe);
});

function verDetalhe(idx){
  const i = resultadosBusca[idx];
  if(!i) return;
  const linha = (t, v, mono=false) =>
    `<dt>${t}</dt><dd class="${mono ? 'mono' : ''}">${esc(v ?? '—')}</dd>`;
  $('#detalheConteudo').innerHTML =
    linha('Código', i.codigo, true) +
    linha('Nome', i.nome || '—') +
    linha('Categoria', i.categoria) +
    linha('Valor de compra', +i.custo ? brl(i.custo) + (+i.custo_estimado ? ' (estimado)' : '') : '—') +
    linha('Preço na loja', brl(i.preco)) +
    linha('Preço no Mercado Livre', +i.preco_ml ? brl(i.preco_ml) : 'preencher tarifa') +
    linha('Quantidade', i.quantidade + ' un.') +
    linha('Total', brl((+i.preco || 0) * (+i.quantidade || 0))) +
    linha('Cadastrado em', i.criado_em, true) +
    (i.atualizado_em ? linha('Atualizado em', i.atualizado_em, true) : '') +
    `<dt>&nbsp;</dt><dd><button class="btn btn-borda btn-p" data-editar-item="${i.id}">Editar peça</button></dd>`;
  $('#painelDetalhe').style.display = 'block';
}

$('#detalheConteudo').addEventListener('click', e => {
  const b = e.target.closest('[data-editar-item]');
  if(b) abrirEdicaoItem(+b.dataset.editarItem);
});

/* ==========================================================================
   MOVIMENTOS
   ========================================================================== */
async function carregarMovimentos(){
  const r = await api('movimentos', 200);
  if(!r.ok) return toast(r.erro, 'erro');
  const m = r.movimentos || [];
  $('#movContador').textContent = plural(m.length,'registro','registros');
  $('#tbodyMovimentos').innerHTML = m.map(x => `
    <tr>
      <td class="num" style="white-space:nowrap">${esc(x.criado_em || '')}</td>
      <td>${esc(x.nome || '—')}</td>
      <td class="num">${esc(x.codigo || '')}</td>
      <td class="num" style="color:${x.delta > 0 ? 'var(--ok)' : x.delta < 0 ? 'var(--perigo)' : 'var(--fg-tenue)'}">
        ${x.delta > 0 ? '+' : ''}${x.delta}</td>
      <td class="num">${x.saldo ?? '—'}</td>
      <td><span class="selo-estado ${x.tipo === 'venda' ? 'selo-ok'
            : x.tipo === 'entrada' ? 'selo-alerta' : 'selo-frio'}">${esc(x.tipo || '—')}</span></td>
      <td class="num" style="color:${x.valor_total != null ? 'var(--laranja)' : 'var(--fg-tenue)'}">${
        x.valor_total != null ? brl(x.valor_total) : '—'}</td>
      <td style="color:var(--fg-fraco)">${esc(x.motivo || '')}</td>
    </tr>`).join('');
  $('#vazioMovimentos').style.display = m.length ? 'none' : 'block';
}

/* ==========================================================================
   COFRE
   ========================================================================== */
async function carregarCofre(){
  const s = await api('vault_status');
  $('#cofreBloqueado').style.display = !s.aberto ? 'block' : 'none';
  $('#cofreAberto').style.display    = s.aberto ? 'block' : 'none';
  if(!s.aberto) setTimeout(() => $('#senhaAcesso').focus(), 50);
  else carregarChaves();
}

$('#btnAbrirCofre').addEventListener('click', desbloquear);
$('#senhaAcesso').addEventListener('keydown', e => { if(e.key === 'Enter') desbloquear(); });

async function desbloquear(){
  const r = await api('vault_abrir', $('#senhaAcesso').value);
  if(!r.ok) return toast(r.erro, 'erro');
  $('#senhaAcesso').value = '';
  carregarCofre();
}

$('#btnBloquear').addEventListener('click', async () => {
  await api('vault_bloquear');
  toast('Cofre bloqueado.');
  carregarCofre();
});

$('#btnTrocarSenha').addEventListener('click', () => {
  $('#senhaAtual').value = $('#senhaNova').value = $('#senhaNova2').value = '';
  abrirModal('overlaySenha');
});

$('#btnConfirmarSenha').addEventListener('click', async () => {
  if($('#senhaNova').value !== $('#senhaNova2').value)
    return toast('As senhas novas não batem.', 'erro');
  const r = await api('vault_trocar_senha', $('#senhaAtual').value, $('#senhaNova').value);
  if(!r.ok) return toast(r.erro, 'erro');
  fecharModal('overlaySenha');
  toast('Senha mestra trocada. ' + plural(r.chaves,'chave recriptografada','chaves recriptografadas') + '.', 'ok');
});

$('#btnAddChave').addEventListener('click', async () => {
  const r = await api('chave_adicionar', $('#chaveNome').value, $('#chaveValor').value);
  if(!r.ok) return toast(r.erro, 'erro');
  $('#chaveNome').value = ''; $('#chaveValor').value = '';
  toast('Chave guardada com segurança.', 'ok');
  carregarChaves();
});

async function carregarChaves(){
  const r = await api('chaves_listar');
  if(!r.ok) return toast(r.erro, 'erro');
  $('#contadorChaves').textContent = plural(r.chaves.length,'chave guardada','chaves guardadas');
  $('#listaChaves').innerHTML = r.chaves.map(c => `
    <div class="chave-linha">
      <span class="chave-nome">${esc(c.nome)}</span>
      <span class="chave-valor" id="valor-${c.id}">••••••••••••</span>
      <button class="icone-btn" title="Mostrar / ocultar" data-olho="${c.id}">${icoOlho}</button>
      <button class="icone-btn" title="Copiar" data-copiar="${c.id}">${icoCopiar}</button>
      <button class="icone-btn perigo" title="Excluir" data-excluir-chave="${c.id}" data-nome="${esc(c.nome)}">${icoLixo}</button>
    </div>`).join('');
  $('#vazioChaves').style.display = r.chaves.length ? 'none' : 'block';
}

$('#listaChaves').addEventListener('click', async e => {
  const olho = e.target.closest('[data-olho]');
  if(olho){
    const id = +olho.dataset.olho, alvo = $('#valor-' + id);
    if(alvo.classList.contains('visivel')){
      alvo.classList.remove('visivel');
      alvo.textContent = '••••••••••••';
      olho.innerHTML = icoOlho;
      return;
    }
    const r = await api('chave_revelar', id);
    if(!r.ok) return toast(r.erro, 'erro');
    alvo.classList.add('visivel');
    alvo.textContent = r.valor;
    olho.innerHTML = icoOlhoOff;
    return;
  }
  const cop = e.target.closest('[data-copiar]');
  if(cop){
    const r = await api('chave_revelar', +cop.dataset.copiar);
    if(!r.ok) return toast(r.erro, 'erro');
    copiar(r.valor);
    return;
  }
  const exc = e.target.closest('[data-excluir-chave]');
  if(exc){
    confirmar('Excluir chave', `Excluir a chave "${exc.dataset.nome}"? Essa ação não pode ser desfeita.`,
      async () => {
        const r = await api('chave_excluir', +exc.dataset.excluirChave);
        if(!r.ok) return toast(r.erro, 'erro');
        toast('Chave excluída.', 'ok');
        carregarChaves();
      });
  }
});

/* ==========================================================================
   AJUSTES
   ========================================================================== */
const cfg = {minimo: 2, som: true};

async function carregarPrecificacao(){
  const r = await api('precificacao_ler');
  if(!r.ok) return;
  PRECOS = r.parametros;
  const p = PRECOS;
  const preencher = (id, v) => { const el = $(id); if(el) el.value = v; };
  preencher('#pcMargem', (p.margem * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcImposto', (p.imposto * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcFixos', (p.custos_fixos * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcFrete', (p.frete * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcPix', (p.taxas.pix * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcDebito', (p.taxas.debito * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcCredito', (p.taxas.credito_vista * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcCredito12', (p.taxas.credito_12x * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcArredonda', p.arredondamento);
  preencher('#pcClassico', (p.ml.comissao.classico * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcPremium', (p.ml.comissao.premium * 100).toFixed(2).replace(/\.?0+$/, ''));
  preencher('#pcLimite', p.ml.limite_tarifa);
  const sel = $('#pcPlano'); if(sel) sel.value = p.ml.plano;
  const selF = $('#pcForma'); if(selF) selF.value = p.forma_tabela;
  $('#pcResumo').innerHTML =
    `<b>${r.com_custo_real}</b> peça(s) já têm custo real e seguem esta conta · ` +
    `<b>${r.estimadas}</b> com custo estimado mantêm o preço antigo · ` +
    `<b>${r.sem_tarifa}</b> esperando a tarifa do Mercado Livre`;
  simularPreco();
}

/* O exemplo ao vivo: o mesmo custo, nos dois canais e em cada forma de
   pagamento. É o que responde "e se eu mudar a margem?" sem salvar nada. */
function simularPreco(){
  const custo = numOu($('#pcSimCusto').value);
  const tarifaTxt = $('#pcSimTarifa').value;
  if(custo <= 0){ $('#pcSimSaida').innerHTML = '<span class="pc-vazio">digite um custo para ver os preços</span>'; return; }
  const loja = vendaDe(custo);
  const ml = vendaMl(custo, tarifaTxt === '' ? null : tarifaTxt);
  const formas = [['Pix', 'pix'], ['Débito', 'debito'], ['Crédito à vista', 'credito_vista'], ['Crédito 12x', 'credito_12x']];
  $('#pcSimSaida').innerHTML = `
    <div class="pc-sim-grade">
      <div class="pc-sim-bloco">
        <b>Loja física</b>
        ${formas.map(([rot, f]) => `<div><span>${rot}</span><i>${brl(vendaDe(custo, f))}</i></div>`).join('')}
        <div class="pc-sim-margem">margem de ${pct(margemLoja(loja, custo))} no preço de tabela</div>
      </div>
      <div class="pc-sim-bloco">
        <b>Mercado Livre</b>
        ${ml === null
          ? '<div class="pc-sim-vazio">preencha a tarifa fixa do anúncio para ver o preço</div>'
          : `<div><span>${PRECOS.ml.plano === 'premium' ? 'Premium' : 'Clássico'}</span><i>${brl(ml)}</i></div>
             <div><span>${PRECOS.ml.plano === 'premium' ? 'Clássico' : 'Premium'}</span><i>${
               brl(vendaMl(custo, tarifaTxt, PRECOS.ml.plano === 'premium' ? 'classico' : 'premium'))}</i></div>
             <div class="pc-sim-margem">margem de ${pct(margemMl(ml, custo, tarifaTxt))}${
               ml >= (PRECOS.ml.limite_tarifa || 79) ? ' · acima de R$ 79, sem tarifa fixa' : ''}</div>`}
      </div>
    </div>`;
}

async function carregarAjustes(){
  carregarPrecificacao();
  const r = await api('config_ler');
  if(!r.ok) return;
  cfg.minimo = r.estoque_minimo;
  cfg.som = !!r.som_bip;
  $('#cfgMinimo').value = cfg.minimo;
  $('#cfgSom').value = cfg.som ? '1' : '0';
  $('#cfgCaminho').textContent = r.db;
  carregarSync();
  carregarVersao(true);
}

['#pcSimCusto', '#pcSimTarifa'].forEach(id =>
  $(id) && $(id).addEventListener('input', simularPreco));

$('#btnSalvarPrecos').addEventListener('click', async () => {
  const p = id => numOu($(id).value) / 100;
  const novos = {
    margem: p('#pcMargem'), imposto: p('#pcImposto'),
    custos_fixos: p('#pcFixos'), frete: p('#pcFrete'),
    taxas: {pix: p('#pcPix'), debito: p('#pcDebito'),
            credito_vista: p('#pcCredito'), credito_12x: p('#pcCredito12')},
    forma_tabela: $('#pcForma').value,
    arredondamento: numOu($('#pcArredonda').value) || 0.01,
    ml: {comissao: {classico: p('#pcClassico'), premium: p('#pcPremium')},
         plano: $('#pcPlano').value,
         limite_tarifa: numOu($('#pcLimite').value) || 79},
  };
  const r = await api('precificacao_salvar', novos);
  if(!r.ok) return toast(r.erro, 'erro');
  PRECOS = r.parametros;
  await carregarPrecificacao();
  toast(r.refeitos
    ? `Parâmetros salvos. ${r.refeitos} peça(s) tiveram o preço refeito.`
    : 'Parâmetros salvos.', 'ok');
  recarregarTelaAtual();
});

$('#btnSalvarCfg').addEventListener('click', async () => {
  const r = await api('config_salvar', $('#cfgMinimo').value, $('#cfgSom').value === '1');
  if(!r.ok) return toast(r.erro, 'erro');
  cfg.minimo = +$('#cfgMinimo').value;
  cfg.som = $('#cfgSom').value === '1';
  toast('Preferências salvas.', 'ok');
});

$('#btnExportar').addEventListener('click', async () => {
  const r = await api('exportar_csv');
  if(!r.ok) return toast(r.erro, 'erro');
  toast(plural(r.linhas,'linha exportada','linhas exportadas') + '. Abrindo a pasta…', 'ok');
  api('abrir_pasta', r.arquivo);
});

$('#btnBackup').addEventListener('click', async () => {
  const r = await api('backup_banco');
  if(!r.ok) return toast(r.erro, 'erro');
  toast('Backup salvo. Abrindo a pasta…', 'ok');
  api('abrir_pasta', r.arquivo);
});

$('#btnConsolidar').addEventListener('click', async () => {
  const d = await api('duplicados_listar');
  const grupos = d.ok ? d.grupos : [];
  if(!grupos.length) return toast('Nenhum duplicado para juntar. Está tudo certo!', 'ok');

  const amostra = grupos.slice(0,4).map(g =>
    `• ${g.nome || g.codigo} (${g.categoria}): ${g.linhas} linhas → ${g.unidades} un.`).join('\n');

  confirmar('Consolidar duplicados',
    `${plural(grupos.length,'código repetido','códigos repetidos')} ${grupos.length === 1 ? 'vai' : 'vão'} virar uma linha só, ` +
    `somando as quantidades. Um backup do banco é feito antes.\n\n${amostra}` +
    (grupos.length > 4 ? `\n… e mais ${grupos.length - 4}.` : ''),
    async () => {
      const r = await api('consolidar_duplicados');
      if(!r.ok) return toast(r.erro, 'erro');
      toast(`Pronto: ${plural(r.grupos,'código juntado','códigos juntados')}, ` +
            `${plural(r.removidas,'linha repetida removida','linhas repetidas removidas')}.`, 'ok');
      carregarDashboard();
    }, 'Consolidar');
});

/* ==========================================================================
   "ESPERANDO VOCÊ" — o que precisa de decisão sua, na primeira tela

   Trabalho que ninguém vê não é feito. As peças sem nome e as que o site não
   tem ficavam escondidas atrás de dois cliques; aqui elas aparecem assim que
   o app abre. O painel some quando não há nada — painel que vive vazio vira
   paisagem e deixa de ser lido.
   ========================================================================== */
async function carregarAtencao(){
  const painel = $('#painelAtencao'), grade = $('#atencaoGrade');
  if(!painel) return;

  const [inc, st] = await Promise.all([api('incompletos'), api('sync_status')]);
  const itens = [];

  if(inc.ok){
    const n = inc.com_ean.length + inc.sem_ean.length;
    if(n) itens.push({n, classe:'alerta',
      txt:`peças sem nome ou preço<br>${inc.unidades_paradas} unidades paradas`,
      ir:() => irPara('estoque', 'completar-ean')});
  }

  if(st.ok && st.sync.ativo){
    const s = st.sync;
    if(s.pendencias) itens.push({n:s.pendencias, classe:'perigo',
      txt:'peças que o site não tem<br>não dá pra vender online',
      ir:() => { irPara('ajustes'); setTimeout(() => $('#btnSyncPend')?.click(), 250); }});
    if(s.na_fila) itens.push({n:s.na_fila, classe:'alerta',
      txt:'esperando subir pro site<br>sobe sozinho quando der',
      ir:() => irPara('ajustes')});
    if(!s.pendencias && !s.na_fila && !s.ultimo_erro && s.ultima_conferencia)
      itens.push({n:'✓', classe:'ok', txt:'site em dia<br>tudo sincronizado', ir:() => irPara('ajustes')});
  }

  painel.style.display = itens.length ? '' : 'none';
  grade.innerHTML = '';
  itens.forEach(i => {
    const el = document.createElement('div');
    el.className = 'atencao-item ' + i.classe;
    el.innerHTML = `<span class="num">${i.n}</span><span class="txt">${i.txt}</span>`;
    el.onclick = i.ir;
    grade.appendChild(el);
  });
}

/* ==========================================================================
   PEÇAS A COMPLETAR

   Aqui a prioridade é velocidade de digitação: são ~130 peças pra preencher.
   Cada linha salva sozinha ao sair do campo, a categoria vem sugerida pelo
   nome, e Enter pula pra próxima peça. Sem botão "salvar tudo", sem modal:
   digitou, saiu do campo, gravou.
   ========================================================================== */
let catsCompletar = [];

function linhaCompletar(it, temEan){
  const cod = temEan ? it.ean : (it.codigo_peca || it.codigo);
  const opts = catsCompletar.map(c =>
    `<option value="${c.slug}"${c.slug === it.categoria_slug ? ' selected' : ''}>${c.nome}</option>`).join('');
  return `<div class="completar-linha" data-id="${it.id}">
    <span class="cod" title="${cod}">${cod}</span>
    <span class="qtd">${it.quantidade} un</span>
    <input class="c-nome"  value="${(it.nome || '').replace(/"/g,'&quot;')}" placeholder="nome da peça">
    <input class="c-preco" value="${+it.custo || ''}" placeholder="compra R$" inputmode="decimal"
           title="Valor de compra. Os preços de venda saem daqui">
    <select class="c-cat"><option value="">— sem categoria —</option>${opts}</select>
    <span class="completar-acoes">
      <button class="c-buscar" data-onde="ml"     data-cod="${cod}" title="Procurar ${cod} no Mercado Livre">ML</button>
      <button class="c-buscar" data-onde="google" data-cod="${cod}" title="Procurar ${cod} no Google">G</button>
      <button class="completar-ok" title="Salvar esta peça">✓</button>
    </span>
  </div>`;
}

async function carregarCompletar(){
  const r = await api('incompletos');
  if(!r.ok) return toast(r.erro, 'erro');
  catsCompletar = r.categorias || [];

  const total = r.com_ean.length + r.sem_ean.length;
  marcarBolha('completar-ean', r.com_ean.length);
  marcarBolha('completar-sem', r.sem_ean.length);
  $('#seloEan').textContent = r.com_ean.length;
  $('#seloSem').textContent = r.sem_ean.length;

  const cab = `<div class="completar-cab">
      <span>código</span><span style="text-align:right">estoque</span>
      <span>nome da peça</span><span>compra</span><span>categoria</span><span></span>
    </div>`;
  const pinta = (el, lista, temEan) => {
    if(!lista.length){
      el.innerHTML = '<div class="completar-vazio">Nada pendente aqui. Tudo com nome e preço.</div>';
      return;
    }
    el.innerHTML =
      `<div class="completar-filtro">
         <input placeholder="filtrar por código ou nome…">
         <span class="conta">${lista.length} peças</span>
       </div>` + cab + lista.map(i => linhaCompletar(i, temEan)).join('');

    /* Filtro só esconde linhas — não recarrega. O que você já digitou numa
       linha continua lá quando ela reaparece. */
    const campo = el.querySelector('.completar-filtro input');
    const conta = el.querySelector('.completar-filtro .conta');
    campo.addEventListener('input', () => {
      const t = campo.value.trim().toLowerCase();
      let visiveis = 0;
      el.querySelectorAll('.completar-linha').forEach(l => {
        const bate = !t || l.textContent.toLowerCase().includes(t)
                     || l.querySelector('.c-nome').value.toLowerCase().includes(t);
        l.style.display = bate ? '' : 'none';
        if(bate) visiveis++;
      });
      conta.textContent = t ? `${visiveis} de ${lista.length}` : `${lista.length} peças`;
    });
  };
  pinta($('#listaEan'), r.com_ean, true);
  pinta($('#listaSem'), r.sem_ean, false);
}

async function salvarLinhaCompletar(linha, avisar){
  const id    = +linha.dataset.id;
  const nome  = linha.querySelector('.c-nome').value.trim();
  const custo = linha.querySelector('.c-preco').value.trim();
  const cat   = linha.querySelector('.c-cat').value;
  if(!nome && !custo) return false;            // linha intocada: não grava à toa

  const r = await api('item_completar', id, nome, custo, cat || null);
  if(!r.ok){ toast(r.erro, 'erro'); return false; }

  linha.classList.remove('salvo');
  void linha.offsetWidth;                      // reinicia a animação
  linha.classList.add('salvo');
  if(avisar) toast('Peça salva.', 'ok');
  return true;
}

/* Digitou o nome → sugere a categoria, se ainda não houver uma escolhida. */
document.addEventListener('input', async (e) => {
  const campo = e.target.closest('.c-nome');
  if(!campo) return;
  const linha = campo.closest('.completar-linha');
  const sel = linha.querySelector('.c-cat');
  if(sel.value) return;                        // respeita escolha manual
  clearTimeout(campo._t);
  campo._t = setTimeout(async () => {
    const s = await api('categoria_sugerir', campo.value);
    if(s.ok && s.slug && !sel.value) sel.value = s.slug;
  }, 350);
});

/* Enter salva e pula pra próxima peça — é o fluxo de quem tem 130 pra fazer. */
document.addEventListener('keydown', async (e) => {
  if(e.key !== 'Enter') return;
  const linha = e.target.closest?.('.completar-linha');
  if(!linha) return;
  e.preventDefault();
  await salvarLinhaCompletar(linha, false);
  const prox = linha.nextElementSibling;
  if(prox && prox.classList.contains('completar-linha')) prox.querySelector('.c-nome').focus();
  else toast('Fim da lista.', 'ok');
});

/* Sair do campo grava. Ninguém precisa lembrar de salvar. */
document.addEventListener('focusout', (e) => {
  const linha = e.target.closest?.('.completar-linha');
  if(!linha) return;
  setTimeout(() => { if(!linha.contains(document.activeElement)) salvarLinhaCompletar(linha, false); }, 80);
});

document.addEventListener('click', async (e) => {
  const b = e.target.closest('.completar-ok');
  if(!b) return;
  if(await salvarLinhaCompletar(b.closest('.completar-linha'), true)) carregarCompletar();
});

/* Abre o navegador com o código já pesquisado. O app não consegue LER esses
   sites (bloqueiam robô), mas abrir a busca pronta poupa a digitação. */
document.addEventListener('click', async (e) => {
  const b = e.target.closest('.c-buscar');
  if(!b) return;
  const r = await api('abrir_busca', b.dataset.cod, b.dataset.onde);
  if(!r.ok) return toast(r.erro, 'erro');
  b.closest('.completar-linha').querySelector('.c-nome').focus();
});

/* ==========================================================================
   SINCRONIZAÇÃO COM O SITE

   A regra desta tela: o usuário não deve precisar pensar nisso. Ele bipa, dá
   deploy, e pronto. A pílula do rodapé responde "está indo?" de relance, e o
   painel de Ajustes só existe para ligar uma vez e para mostrar as peças que
   pedem uma decisão dele (as que o site ainda não tem).
   ========================================================================== */
let syncEstado = null;
let syncPendencias = [];

function pintarPilula(s){
  const p = $('#pillSync');
  if(!p) return;
  const txt = p.querySelector('.txt');
  p.hidden = false;
  p.classList.remove('em-dia','fila','off','ruim');

  if(!s || !s.configurado){ p.hidden = true; return; }   // nunca ligou: não polui
  if(!s.ativo)            { p.className = 'pill-scanner pill-sync off';   txt.textContent = 'Site desligado'; return; }
  if(s.ultimo_erro)       { p.className = 'pill-scanner pill-sync ruim';  txt.textContent = 'Site sem conexão'; return; }
  if(s.na_fila > 0)       { p.className = 'pill-scanner pill-sync fila';
                            txt.textContent = s.na_fila + (s.na_fila === 1 ? ' esperando' : ' esperando'); return; }
  p.className = 'pill-scanner pill-sync em-dia';
  txt.textContent = 'Site em dia';
}

async function carregarSync(){
  const r = await api('sync_status');
  if(!r.ok) return;
  const s = syncEstado = r.sync;

  pintarPilula(s);

  const selo = $('#syncSelo');
  if(selo){
    selo.className = 'sync-selo' + (s.ativo ? (s.ultimo_erro ? ' ruim' : ' ligada') : '');
    selo.textContent = !s.ativo ? 'desligada' : (s.ultimo_erro ? 'sem conexão' : 'ligada');
  }

  const lig = $('#syncLigado'), des = $('#syncDesligado');
  if(lig && des){ lig.hidden = !s.ativo; des.hidden = !!s.ativo; }

  if(s.ativo){
    $('#syncFila').textContent   = s.na_fila;
    $('#syncPend').textContent   = s.pendencias;
    /* Cadastro viaja de minuto em minuto, não de cinco em cinco segundos como
       o estoque: ver o número baixando é o que mostra que está andando. */
    /* Cadastro novo e peça apagada contam no mesmo número: os dois são
       "coisa que os outros computadores ainda não sabem". */
    $('#syncCatalogo').textContent = (s.catalogo_fila || 0) + (s.exclusoes_fila || 0);
    $('#syncCatalogo').parentElement.title = s.ultimo_catalogo
      ? `${s.catalogo_total || 0} peças aqui · ${s.exclusoes_fila || 0} apagada(s) a avisar · ` +
        `última troca às ${s.ultimo_catalogo.slice(11)}`
      : 'cadastro das peças indo para os seus outros computadores';
    $('#syncQuando').textContent = s.ultima_sync ? s.ultima_sync.slice(11) : '—';
    const err = $('#syncErro');
    err.hidden = !s.ultimo_erro;
    if(s.ultimo_erro) err.textContent = 'Última tentativa falhou: ' + s.ultimo_erro +
      ' — nada se perdeu, o app tenta de novo sozinho.';
  }
}

$('#btnSyncLigar')?.addEventListener('click', async () => {
  const url = $('#syncUrl').value.trim(), token = $('#syncToken').value.trim();
  if(!url || !token) return toast('Preencha o endereço e a chave.', 'erro');
  const r = await api('sync_configurar', url, token, true);
  if(!r.ok) return toast(r.erro, 'erro');
  $('#syncToken').value = '';
  toast('Sincronização ligada. O que estiver na fila sobe em instantes.', 'ok');
  carregarSync();
});

$('#btnSyncDesligar')?.addEventListener('click', async () => {
  const r = await api('sync_configurar', syncEstado?.url || '', '', false);
  if(!r.ok) return toast(r.erro, 'erro');
  toast('Sincronização desligada. Você continua bipando normalmente.', 'ok');
  carregarSync();
});

$('#btnSyncAgora')?.addEventListener('click', async (e) => {
  const b = e.currentTarget; const antes = b.textContent;
  b.disabled = true; b.textContent = 'Sincronizando…';
  const r = await api('sync_agora');
  b.disabled = false; b.textContent = antes;
  if(!r.ok) return toast(r.erro, 'erro');
  toast('Sincronizado.', 'ok');
  carregarSync(); carregarDashboard();
});

function pintarPendencias(){
  const cx = $('#pendLista');
  if(syncPendencias.length){
    cx.innerHTML = syncPendencias.map(p => `<div class="item">
        <span class="cod">${p.codigo}</span>
        <span class="nm">${p.nome || '<i>sem nome</i>'}</span>
        <span class="qt">${p.quantidade} un.</span>
      </div>`).join('');
    return;
  }
  /* Vazio é ambíguo: pode ser "tudo cadastrado" ou "nunca perguntei ao site".
     Dizer a coisa errada aqui faz o usuário achar que está tudo certo quando
     na verdade ninguém checou. */
  cx.innerHTML = syncEstado?.ultima_conferencia
    ? `<div class="completar-vazio">Nenhuma. Conferido em ${syncEstado.ultima_conferencia}:
       todas as peças bipadas já existem no site.</div>`
    : `<div class="completar-vazio">Ainda não conferi com o site.<br>
       <span style="font-size:12px">Clique em <b>Conferir com o site</b> para descobrir
       quais das suas peças ainda não têm produto na loja.</span></div>`;
}

$('#btnSyncPend')?.addEventListener('click', async () => {
  const r = await api('sync_pendencias');
  if(!r.ok) return toast(r.erro, 'erro');
  syncPendencias = r.pendencias || [];
  pintarPendencias();
  abrirModal('overlayPend');
});

$('#btnPendConferir')?.addEventListener('click', async (e) => {
  const b = e.currentTarget, antes = b.textContent;
  b.disabled = true; b.textContent = 'Perguntando ao site…';
  const r = await api('sync_conferir');
  b.disabled = false; b.textContent = antes;
  if(!r.ok) return toast(r.erro, 'erro');

  await carregarSync();
  const p = await api('sync_pendencias');
  syncPendencias = p.ok ? (p.pendencias || []) : [];
  pintarPendencias();
  toast(r.quantos_faltam
    ? `${r.quantos_faltam} peça(s) ainda não existem no site.`
    : 'Tudo que você tem já está cadastrado no site.', 'ok');
});

$('#btnPendCopiar')?.addEventListener('click', () => {
  const txt = syncPendencias.map(p => [p.codigo, p.nome || '', p.quantidade, p.preco || 0].join(';')).join('\n');
  copiar('codigo;nome;quantidade;preco\n' + txt);
});

/* ==========================================================================
   ÁREA DO VENDEDOR

   Uma tela, uma tarefa: bipar o que o cliente leva e fechar. Todo o resto do
   app — cadastro, ajustes, sincronização — fica atrás da senha, porque um
   vendedor no meio do expediente não deveria conseguir mexer nisso por engano.

   A lista vive só na memória até o "FECHAR VENDA". Enquanto o vendedor não
   confirma, nada saiu do estoque — então cancelar é sempre seguro.
   ========================================================================== */
let vendaItens = [];      // [{id, codigo, nome, preco, estoque, minimo, foto, quantidade, desc}]

const brlv = v => 'R$ ' + (+v || 0).toFixed(2).replace('.', ',');

/* Subtotal, desconto e total numa função só — assim a tela, o comprovante e
   o que vai pro backend nunca calculam de jeitos diferentes.

   Há dois descontos que se somam: o da LINHA (% que o vendedor dá numa peça
   específica, no popup ou na lista) e o GERAL (no rodapé, sobre o que sobrou).
   O backend só conhece um desconto por venda, então os dois viajam somados.

   O desconto não tem teto de política: o vendedor dá quanto quiser. O único
   limite é aritmético — não existe venda de valor negativo, então o desconto
   para no que sobrou e o total encosta em zero. */
function vendaContas(){
  let subtotal = 0, descLinhas = 0;
  vendaItens.forEach(it => {
    const bruto = (+it.preco || 0) * it.quantidade;
    subtotal += bruto;
    descLinhas += bruto * limitar(+it.desc || 0, 0, 100) / 100;
  });
  const base = subtotal - descLinhas;
  const tipo = $('#vendaTipoDesc')?.dataset.tipo || 'porcento';
  const bruto = Math.max(0, parseFloat(($('#vendaDesconto')?.value || '0').replace(',', '.')) || 0);
  const pedido = tipo === 'porcento' ? base * (bruto / 100) : bruto;
  const geral = Math.min(pedido, base);
  const desconto = descLinhas + geral;
  return {subtotal, descLinhas, geral, desconto, total: subtotal - desconto,
          tipo, bruto, pedido, base, estourou: pedido > base + 0.005};
}

function vendaPintar(){
  const lista = $('#vendaLista'), vazio = $('#vendaVazio');
  vazio.hidden = vendaItens.length > 0;
  $('#vendaCab').hidden = vendaItens.length === 0;

  lista.innerHTML = vendaItens.map((it, i) => {
    const nome = it.nome || '(sem nome)';
    const bruto = (+it.preco || 0) * it.quantidade;
    const desc = limitar(+it.desc || 0, 0, 100);
    const liquido = bruto * (1 - desc / 100);
    const noLimite = it.quantidade >= it.estoque;
    return `
    <div class="venda-item" data-i="${i}">
      <button type="button" class="vi-abrir" data-acao="abrir" aria-label="Ver detalhes de ${esc(nome)}">
        ${fotoOuIcone(it, 'vi-thumb')}
        <span class="vi-info">
          <span class="vi-nome">${esc(nome)}</span>
          <span class="vi-sub"><span class="mono">${esc(it.codigo)}</span> · ${it.preco ? brlv(it.preco) + ' cada' : 'sem preço cadastrado'}</span>
          ${it.estoque <= 0 ? '<span class="vi-aviso">Sem estoque no sistema</span>'
            : noLimite ? `<span class="vi-aviso max">Máximo: ${it.estoque} em estoque</span>` : ''}
        </span>
      </button>
      <div class="venda-qtd" role="group" aria-label="Quantidade de ${esc(nome)}">
        <button type="button" data-acao="menos" aria-label="Menos uma unidade">−</button>
        <input type="number" min="1" max="${Math.max(1, it.estoque)}" value="${it.quantidade}" data-acao="qtd" aria-label="Quantidade">
        <button type="button" data-acao="mais" aria-label="Mais uma unidade"
                ${noLimite ? 'disabled title="Já está todo o estoque na venda"' : ''}>+</button>
      </div>
      <label class="venda-desc">
        <input type="number" min="0" max="100" step="0.5" inputmode="decimal" placeholder="0"
               value="${desc || ''}" data-acao="desc" aria-label="Desconto em % de ${esc(nome)}"><span>%</span>
      </label>
      <div class="vi-total">${brlv(liquido)}${desc > 0 ? `<small>${brlv(bruto)}</small>` : ''}</div>
      <button type="button" class="venda-tirar" data-acao="tirar" aria-label="Tirar ${esc(nome)} da venda">✕</button>
    </div>`;
  }).join('');

  const c = vendaContas();
  /* Subtotal e desconto só aparecem quando há desconto. Sem ele, três números
     empilhados competiriam com o único que importa. */
  $('#vendaSubtotalLinha').hidden = c.desconto <= 0;
  $('#vendaDescontoLinha').hidden = c.desconto <= 0;
  $('#vendaSubtotal').textContent = brlv(c.subtotal);
  $('#vendaDescontoVal').textContent = '− ' + brlv(c.desconto);
  $('#vendaTotal').textContent = brlv(c.total);
  $('#vendaFechar').disabled = vendaItens.length === 0;
  $$('.venda-chips [data-pct]').forEach(b => b.setAttribute(
    'aria-pressed', String(c.tipo === 'porcento' && c.bruto === +b.dataset.pct)));

  const pecas = vendaItens.reduce((s, it) => s + it.quantidade, 0);
  $('#vendaDica').textContent = vendaItens.length
    ? `${pecas} ${pecas === 1 ? 'peça' : 'peças'} na venda — bipe mais ou feche`
    : 'Bipe a peça que o cliente vai levar';

  /* O painel da busca cobre a venda: o resumo no botão de voltar é o que
     impede a pessoa de achar que a peça não entrou. */
  $('#vendaBuscaResumo').textContent = pecas
    ? `${pecas} ${pecas === 1 ? 'peça' : 'peças'} · ${brlv(c.total)}` : 'vazia';
  if(vendaBusca && !$('#vendaBuscaPainel').hidden) vendaBusca.repintar();
}

/* A única porta para pôr peça na venda: leitura do bipador, botão "+ Venda"
   da busca e o popup. `definir` troca quantidade e desconto (popup); sem ele,
   soma à quantidade que já estava (bipar de novo = mais uma unidade). */
function vendaColocar(dados, quantidade, desc, definir){
  const estoque = +(dados.quantidade ?? dados.estoque ?? 0);
  const nome = dados.nome || dados.codigo;
  let linha = vendaItens.find(x => x.id === dados.id);

  /* O balcão não vende o que o sistema não tem. Se a peça está na mão e o
     sistema diz zero, a contagem está errada e quem cuida do estoque corrige
     -- vender por cima só espalharia o erro para o caixa e para a loja. */
  if(estoque <= 0){
    beep('erro');
    toast(`${nome}: sem estoque no sistema. Avise quem cuida do estoque para corrigir a contagem.`, 'erro');
    return {ok: false};
  }

  const pedido = definir ? quantidade : (linha ? linha.quantidade : 0) + quantidade;
  const final = Math.min(Math.max(1, pedido), estoque);
  const cortou = pedido > estoque;

  if(linha){
    linha.quantidade = final;
    if(definir) linha.desc = desc;
    linha.estoque = estoque;
    if(dados.foto) linha.foto = dados.foto;
  }else{
    linha = {id: dados.id, codigo: dados.codigo, nome: dados.nome, preco: dados.preco,
             estoque, minimo: dados.minimo || 0, foto: dados.foto || '',
             quantidade: final, desc: desc || 0};
    vendaItens.push(linha);
  }
  if(cortou){
    beep('erro');
    toast(`${nome}: só há ${estoque} em estoque. A quantidade ficou em ${final}.`, 'erro');
  }else{
    /* Som diferente quando o estoque está no fim: o vendedor percebe sem
       precisar ler, no meio do atendimento. */
    beep(estoque <= cfg.minimo ? 'alerta' : 'ok');
  }
  vendaPintar();

  const el = $$('#vendaLista .venda-item').find(x => +x.dataset.i === vendaItens.indexOf(linha));
  if(el){ el.classList.add('nova'); el.scrollIntoView({block:'nearest', behavior:'smooth'}); }
  return {ok: true, cortou};
}

async function vendaAdicionar(codigo){
  const r = await api('venda_bipar', codigo);
  if(!r.ok){ beep('erro'); return; }

  if(!r.achou){
    /* Código desconhecido: avisa e não trava a venda. O vendedor segue
       vendendo o resto e avisa quem cuida do estoque. */
    beep('erro');
    const lista = $('#vendaLista');
    const aviso = document.createElement('div');
    aviso.className = 'venda-alerta';
    aviso.innerHTML = `<b>Peça não cadastrada</b>
      <span>O código <span class="mono">${esc(codigo)}</span> não está no sistema.
      Venda normalmente e avise quem cuida do estoque.</span>`;
    lista.prepend(aviso);
    $('#vendaVazio').hidden = true;
    setTimeout(() => aviso.remove(), 8000);
    return;
  }

  vendaColocar(r.item, 1, 0, false);
}

$('#vendaLista')?.addEventListener('click', (e) => {
  const b = e.target.closest('[data-acao]');
  if(!b) return;
  const i = +b.closest('.venda-item').dataset.i;
  const acao = b.dataset.acao;
  if(acao === 'abrir'){ abrirPeca(vendaItens[i].id, 'vendas', null, b); return; }
  if(acao === 'mais')  vendaItens[i].quantidade = Math.min(vendaItens[i].estoque, vendaItens[i].quantidade + 1);
  if(acao === 'menos') vendaItens[i].quantidade = Math.max(1, vendaItens[i].quantidade - 1);
  if(acao === 'tirar') vendaItens.splice(i, 1);
  if(acao === 'mais' || acao === 'menos' || acao === 'tirar') vendaPintar();
});

$('#vendaLista')?.addEventListener('change', (e) => {
  const campo = e.target.closest('[data-acao="qtd"], [data-acao="desc"]');
  if(!campo) return;
  const i = +campo.closest('.venda-item').dataset.i;
  if(campo.dataset.acao === 'qtd'){
    const it = vendaItens[i], pedido = Math.max(1, parseInt(campo.value) || 1);
    it.quantidade = Math.min(pedido, Math.max(1, it.estoque));
    if(pedido > it.estoque){
      beep('erro');
      toast(`${it.nome || it.codigo}: só há ${it.estoque} em estoque.`, 'erro');
    }
  }
  else vendaItens[i].desc = limitar(aNumero(campo.value), 0, 100);
  vendaPintar();
});

$('#vendaLimpar')?.addEventListener('click', () => {
  if(!vendaItens.length) return;
  vendaItens = [];
  $('#vendaDesconto').value = '';
  vendaPintar();
});

/* ------------------------------------------------------ desconto geral */
$('#vendaDesconto')?.addEventListener('input', vendaPintar);

$('#vendaTipoDesc')?.addEventListener('click', (e) => {
  const b = e.currentTarget;
  const virou = b.dataset.tipo === 'reais' ? 'porcento' : 'reais';
  b.dataset.tipo = virou;
  b.textContent = virou === 'porcento' ? '%' : 'R$';
  b.setAttribute('aria-label', 'Tipo do desconto: ' + (virou === 'porcento' ? 'porcentagem' : 'reais'));
  vendaPintar();
});

$('#vendaDescZerar')?.addEventListener('click', () => {
  $('#vendaDesconto').value = '';
  vendaPintar();
});

/* Atalhos de desconto: clicar de novo no que já está marcado desmarca. */
document.querySelector('.venda-chips')?.addEventListener('click', (e) => {
  const b = e.target.closest('[data-pct]');
  if(!b) return;
  const tipo = $('#vendaTipoDesc'), campo = $('#vendaDesconto');
  const jaEstava = tipo.dataset.tipo === 'porcento' && +campo.value === +b.dataset.pct;
  tipo.dataset.tipo = 'porcento'; tipo.textContent = '%';
  tipo.setAttribute('aria-label', 'Tipo do desconto: porcentagem');
  campo.value = jaEstava ? '' : b.dataset.pct;
  vendaPintar();
});

$('#vendaFechar')?.addEventListener('click', async (e) => {
  const b = e.currentTarget;
  const c = vendaContas();

  /* Desconto maior que a venda quase sempre é dedo errado — R$ 500 onde ia
     R$ 50. Pergunta antes, mas não impede: quem manda no preço é o vendedor. */
  if(c.estourou && !confirm(
      `O desconto geral (${brlv(c.pedido)}) ` +
      `é maior que o que sobrou da venda (${brlv(c.base)}).\n\nO total vai ficar R$ 0,00. Confirma?`)) return;

  b.disabled = true; b.textContent = 'Registrando…';
  const r = await api('venda_confirmar',
    vendaItens.map(it => ({id: it.id, quantidade: it.quantidade})),
    Math.round(c.desconto * 100) / 100);
  b.textContent = 'Fechar venda';

  if(!r.ok){
    b.disabled = false;
    /* Outra máquina vendeu a mesma peça enquanto esta venda estava aberta:
       acerta a lista com o estoque de agora, e quem vende confere e fecha de novo. */
    (r.excedidos || []).forEach(x => {
      const it = vendaItens.find(v => v.id === x.id);
      if(!it) return;
      it.estoque = x.estoque;
      if(x.estoque <= 0) vendaItens.splice(vendaItens.indexOf(it), 1);
      else it.quantidade = Math.min(it.quantidade, x.estoque);
    });
    if(r.excedidos) vendaPintar();
    return toast(r.erro, 'erro');
  }

  $('#reciboTitulo').textContent =
    `Venda registrada — ${r.pecas} ${r.pecas === 1 ? 'peça' : 'peças'}`;
  $('#reciboCorpo').innerHTML =
    (r.avisos && r.avisos.length
      ? `<div class="recibo-aviso"><b>Atenção:</b><br>${r.avisos.map(esc).join('<br>')}</div>`
      : '') +
    r.vendidos.map(v => `<div class="recibo-linha">
        <span>${v.quantidade}× ${esc(v.nome)}</span>
        <span>${brlv(v.valor)}</span>
      </div>`).join('') +
    (c.desconto > 0 ? `<div class="recibo-linha">
        <span>Subtotal</span><span>${brlv(c.subtotal)}</span>
      </div>
      <div class="recibo-linha recibo-desconto">
        <span>Desconto${c.descLinhas === 0 && c.tipo === 'porcento' && c.bruto > 0 ? ` (${c.bruto}%)` : ''}</span>
        <span>− ${brlv(c.desconto)}</span>
      </div>` : '') +
    `<div class="recibo-total"><span>TOTAL</span><b>${brlv(c.total)}</b></div>`;

  vendaItens = [];
  $('#vendaDesconto').value = '';
  vendaPintar();
  abrirModal('overlayRecibo');
});

$('#reciboOk')?.addEventListener('click', () => {
  $('#overlayRecibo').classList.remove('aberto');
});

$('#vendaSair')?.addEventListener('click', () => {
  if(vendaItens.length && !confirm('Tem peça na venda que ainda não foi fechada. Sair e perder a lista?')) return;
  vendaItens = [];
  $('#venda').hidden = true;
  $('#porta').hidden = false;
});

/* ==========================================================================
   PORTA DE ENTRADA
   ========================================================================== */
function abrirModoVendedor(){
  $('#porta').hidden = true;
  $('#venda').hidden = false;
  vendaItens = [];
  vendaPintar();
}

async function abrirModoAdmin(){
  $('#porta').hidden = true;
  $('#venda').hidden = true;
  if(!iniciadoAdmin) await iniciarAdmin();
}

$('#portaVendedor')?.addEventListener('click', abrirModoVendedor);

$('#portaAdmin')?.addEventListener('click', async () => {
  const st = await api('vault_status');
  if(st.ok && !st.configurado){ abrirModoAdmin(); return; }  // sem cofre, sem tranca
  $('#portaSenha').hidden = false;
  $('#portaSenhaCampo').focus();
});

/* Sair do administrador: volta para a porta. Como a porta pede a senha de novo
   ao escolher ADMINISTRADOR, isto também tranca o modo completo -- quem pega o
   computador depois não entra só porque ele ficou aberto. */
$('#btnAdmSair')?.addEventListener('click', () => {
  document.querySelectorAll('.overlay.aberto').forEach(o => o.classList.remove('aberto'));
  $('#portaSenha').hidden = true;
  $('#portaErro').hidden = true;
  $('#portaSenhaCampo').value = '';
  $('#porta').hidden = false;
});

$('#portaVoltar')?.addEventListener('click', () => {
  $('#portaSenha').hidden = true;
  $('#portaErro').hidden = true;
  $('#portaSenhaCampo').value = '';
});

async function tentarEntrarAdmin(){
  const senha = $('#portaSenhaCampo').value;
  if(!senha) return;
  const r = await api('admin_entrar', senha);
  if(!r.ok){
    $('#portaErro').textContent = r.erro || 'Senha incorreta.';
    $('#portaErro').hidden = false;
    $('#portaSenhaCampo').select();
    return;
  }
  $('#portaSenhaCampo').value = '';
  $('#portaSenha').hidden = true;
  $('#portaErro').hidden = true;
  abrirModoAdmin();
}
$('#portaEntrar')?.addEventListener('click', tentarEntrarAdmin);
$('#portaSenhaCampo')?.addEventListener('keydown', e => { if(e.key === 'Enter') tentarEntrarAdmin(); });

/* ==========================================================================
   CHECKLIST — recontagem e organização

   O estoque cresceu bipando: sabe-se QUANTO tem, mas não de onde veio nem por
   quanto foi comprado. Esta tela existe pra zerar essa dívida uma peça por vez.

   A pessoa está de pé na frente da prateleira com a peça na mão. Então a tela
   mostra tudo que ajuda a decidir se o que ela tem bate com o que o sistema
   diz — foto, giro, custo, margem — e deixa corrigir ali mesmo.
   ========================================================================== */
let chkItem = null;
let chkFeitas = [];        /* o que ja foi conferido, como veio do backend */
let chkUltima = null;      /* id da ultima confirmada, para ela piscar na lista */

function chkNum(rot, val, classe){
  return `<div class="chk-num"><div class="rot">${rot}</div>
          <div class="val ${classe || ''}">${val}</div></div>`;
}

function chkPintarCartao(it){
  const cx = $('#chkCartao');
  const foto = it.foto
    ? `<div class="chk-foto tem" id="chkFoto" title="Clique para trocar a foto">
         <img src="${esc(it.foto)}" alt=""></div>`
    : `<div class="chk-foto" id="chkFoto" title="Clique para adicionar">
         <span class="chk-foto-icone">${ICO.camera}</span>
         <span class="chk-foto-txt">ADICIONAR<br>FOTO</span></div>`;

  const v = it.vendas || {unidades:0, vezes:0};
  const custo = +it.custo
    ? brlv(it.custo) + (it.custo_estimado
        ? ' <span style="font-size:12px;color:var(--fg-tenue)">estimado</span>' : '')
    : '—';
  const margem = (it.margem === null || it.margem === undefined)
    ? '<span class="val fraco">sem custo ainda</span>'
    : `${brlv(it.margem)} <span style="font-size:13px;color:var(--fg-tenue)">(${(it.margem_pct || 0).toFixed(1).replace('.', ',')}% líq.)</span>`;

  cx.innerHTML = `
    <div class="chk-cartao nova">
      <div class="chk-topo">
        ${foto}
        <div>
          <div class="chk-nome">${esc(it.nome || '(peça sem nome)')}</div>
          <div class="chk-sub">${esc(it.ean || it.codigo_peca || it.codigo)}${
            it.ean && it.codigo_peca ? ' · ' + esc(it.codigo_peca) : ''}</div>
          <div class="chk-cat">${esc(it.categoria || '')}${
            it.revisado ? ' · <span style="color:var(--ok)">já conferida</span>' : ''}</div>

          <div class="chk-numeros-grade">
            ${chkNum('No sistema', it.quantidade + ' un', 'laranja')}
            ${chkNum('Vendas 30 dias', v.unidades + ' un', v.unidades ? 'ok' : 'fraco')}
            ${chkNum('Preço na loja', it.preco ? brlv(it.preco) : '—')}
            ${chkNum('Preço no ML', +it.preco_ml ? brlv(it.preco_ml) : 'preencher tarifa', +it.preco_ml ? '' : 'fraco')}
            ${chkNum('Valor de compra', custo)}
            ${chkNum('Margem na loja', margem)}
          </div>
        </div>
      </div>

      <div class="chk-contagem">
        <div class="campo">
          <label>Contei na prateleira</label>
          <input type="number" id="chkContei" min="0" value="${it.quantidade}">
        </div>
        <span class="chk-dif" id="chkDif"></span>
        <button class="btn btn-laranja" id="chkConfirmar">CONFERIDO</button>
      </div>

      <div class="chk-acoes">
        <button class="btn btn-borda" id="chkBtnFoto">${ICO.camera} Foto</button>
        <button class="btn btn-borda" id="chkBtnCompra">＋ Registrar compra</button>
      </div>

      <div class="chk-compras">
        <h4>DE ONDE VEIO</h4>
        ${(it.compras && it.compras.length)
          ? it.compras.map(c => `<div class="chk-compra">
              <div>
                <div class="lote">${esc(c.lote)}</div>
                <div class="forn">${esc(c.fornecedor || 'sem fornecedor')} · ${esc(c.data || '')} · ${c.quantidade} un</div>
              </div>
              <div class="val">${brlv(c.preco_compra)}<div class="forn" style="text-align:right">cada</div></div>
            </div>`).join('')
          : '<div class="chk-sem-compra">Nenhuma compra registrada. Sem isso não dá pra saber a margem desta peça.</div>'}
      </div>
    </div>`;

  chkAtualizarDif();
}

function chkAtualizarDif(){
  const campo = $('#chkContei'); if(!campo || !chkItem) return;
  const d = (parseInt(campo.value) || 0) - chkItem.quantidade;
  const el = $('#chkDif');
  el.className = 'chk-dif ' + (d > 0 ? 'mais' : d < 0 ? 'menos' : '');
  el.textContent = d === 0 ? 'bate com o sistema'
    : (d > 0 ? `+${d} a mais que o sistema` : `${d} a menos que o sistema`);
}

async function chkBipar(codigo){
  chkUltima = null;
  const r = await api('checklist_bipar', codigo);
  if(!r.ok){ beep('erro'); return toast(r.erro, 'erro'); }

  if(!r.achou){
    beep('erro');
    chkItem = null;
    $('#chkCartao').innerHTML = `
      <div class="chk-nova">
        <b>Peça não cadastrada</b>
        <p>O código <span class="mono">${esc(r.codigo)}</span> não existe no sistema.
        ${r.ean_valido ? 'É um EAN válido.' : 'Não é um EAN — parece código de fábrica ou distribuidora.'}</p>
        <button class="btn btn-laranja" id="chkCadastrar">CADASTRAR ESTA PEÇA</button>
      </div>`;
    $('#chkCadastrar').onclick = () => {
      /* Manda pro fluxo que já existe de cadastro, com o código pronto —
         em vez de inventar um segundo jeito de cadastrar peça. */
      irPara('estoque', 'bipagem');
      setTimeout(() => adicionarBip(r.codigo), 120);
    };
    return;
  }

  chkItem = r.item;
  beep('ok');
  chkPintarCartao(chkItem);
  if(chkItem.resumo) chkPintarProgresso(chkItem.resumo);
}

function chkPintarProgresso(resumo){
  $('#chkTotal').textContent      = resumo.total;
  $('#chkRevisadas').textContent  = resumo.revisadas;
  $('#chkPendentes').textContent  = resumo.pendentes;
  $('#chkSeloPend').textContent   = resumo.pendentes;
  $('#chkHoje').textContent       = resumo.hoje || 0;
  $('#chkBarra').style.width = resumo.total
    ? Math.round((resumo.revisadas / resumo.total) * 100) + '%' : '0%';
  marcarBolha('checklist', resumo.pendentes);
}

async function carregarChecklist(){
  const r = await api('checklist_pendentes');
  if(!r.ok) return;
  chkPintarProgresso(r.resumo);

  $('#chkFila').innerHTML = r.pendentes.length
    ? r.pendentes.map(p => `
        <div class="chk-item" data-codigo="${esc(p.codigo)}">
          ${p.foto ? `<img class="chk-mini" src="${esc(p.foto)}" alt="">`
                   : `<div class="chk-mini-vazia">${ICO.camera}</div>`}
          <div>
            <div class="nm">${esc(p.nome || '(sem nome)')}</div>
            <div class="cd">${esc(p.ean || p.codigo_peca || p.codigo)} · ${esc(p.categoria || '')}</div>
          </div>
          <div class="qt">${p.quantidade} un</div>
        </div>`).join('')
    : '<div class="completar-vazio">Tudo conferido. Nenhuma peça esperando.</div>';

  chkFeitas = r.conferidas || [];
  chkPintarFeitas();
}

/* --- já checklistadas ---------------------------------------------------
   A conferência é trabalho longo e sem memória: no meio da prateleira a
   pessoa esquece se já bipou aquela pastilha e reconta a mesma peça de novo.
   Esta lista responde isso de relance -- e guarda a contagem que ela
   confirmou, não a que o sistema achava que tinha. */
function chkQuando(t){
  /* Dia de hoje montado na mao, e nao com toISOString(): aquele devolve UTC,
     e depois das 21h aqui ja e o dia seguinte la -- a conferencia da noite
     apareceria datada de amanha. */
  if(!t) return '';
  const [dia, hora] = String(t).split(' ');
  const n = new Date();
  const hoje = `${n.getFullYear()}-${String(n.getMonth()+1).padStart(2,'0')}-${
                 String(n.getDate()).padStart(2,'0')}`;
  if(dia === hoje) return hora || 'hoje';
  const [, mes, d] = dia.split('-');
  return `${d}/${mes}` + (hora ? ' ' + hora : '');
}

function chkSelo(ajuste){
  if(!ajuste) return '<span class="chk-ajuste bateu">bateu</span>';
  return `<span class="chk-ajuste ${ajuste > 0 ? 'mais' : 'menos'}">${
    ajuste > 0 ? '+' + ajuste : ajuste}</span>`;
}

function chkPintarFeitas(){
  const busca = ($('#chkBuscaFeitas')?.value || '').trim().toLowerCase();
  const lista = busca
    ? chkFeitas.filter(p => [p.nome, p.codigo, p.ean, p.codigo_peca, p.categoria]
        .some(c => (c || '').toLowerCase().includes(busca)))
    : chkFeitas;

  $('#chkSeloFeitas').textContent = chkFeitas.length;
  $('#chkFeitas').innerHTML = lista.length
    ? lista.map(p => `
        <div class="chk-item feita${p.id === chkUltima ? ' nova' : ''}" data-codigo="${esc(p.codigo)}" data-id="${p.id}">
          ${p.foto ? `<img class="chk-mini" src="${esc(p.foto)}" alt="">`
                   : `<div class="chk-mini-vazia">${ICO.camera}</div>`}
          <div>
            <div class="nm">${esc(p.nome || '(sem nome)')}</div>
            <div class="cd">${esc(p.ean || p.codigo_peca || p.codigo)}${chkSelo(p.ajuste)}</div>
          </div>
          <div class="conf">
            <div class="un">${p.quantidade} un</div>
            <div class="quando">${esc(chkQuando(p.revisado_em))}</div>
          </div>
          <button class="chk-desfazer" data-desfazer="${p.id}"
                  title="Devolve a peça para a fila de pendentes">DESFAZER</button>
        </div>`).join('')
    : `<div class="completar-vazio">${busca
        ? 'Nenhuma conferida com esse nome ou código.'
        : 'Nada conferido ainda. O que você confirmar aparece aqui.'}</div>`;
}

$('#chkInput')?.addEventListener('keydown', (e) => {
  if(e.key !== 'Enter') return;
  const v = e.target.value.trim();
  if(v){ chkBipar(v); e.target.select(); }
});

$('#chkFila')?.addEventListener('click', (e) => {
  const item = e.target.closest('.chk-item');
  if(!item) return;
  chkBipar(item.dataset.codigo);
  $('#chkCartao').scrollIntoView({behavior:'smooth', block:'nearest'});
});

$('#chkBuscaFeitas')?.addEventListener('input', chkPintarFeitas);

$('#chkFeitas')?.addEventListener('click', async (e) => {
  const btn = e.target.closest('[data-desfazer]');
  if(btn){
    /* Desfaz so o carimbo de conferida. O ajuste de estoque fica: a contagem
       na mao aconteceu de verdade, desfaze-la aqui seria inventar outra. */
    btn.disabled = true;
    const r = await api('checklist_reabrir', +btn.dataset.desfazer);
    if(!r.ok){ btn.disabled = false; return toast(r.erro, 'erro'); }
    toast('Voltou para a fila de pendentes. O estoque não mudou.', 'ok');
    chkPintarProgresso(r.resumo);
    chkFeitas = r.conferidas || [];
    chkPintarFeitas();
    carregarChecklist();
    return;
  }
  const item = e.target.closest('.chk-item');
  if(!item) return;
  chkBipar(item.dataset.codigo);
  $('#chkCartao').scrollIntoView({behavior:'smooth', block:'nearest'});
});

document.addEventListener('input', (e) => {
  if(e.target.id === 'chkContei') chkAtualizarDif();
});

document.addEventListener('click', async (e) => {
  /* --- conferir --- */
  if(e.target.id === 'chkConfirmar'){
    const b = e.target; b.disabled = true; b.textContent = 'SALVANDO…';
    const r = await api('checklist_confirmar', chkItem.id, $('#chkContei').value, true);
    b.disabled = false; b.textContent = 'CONFERIDO';
    if(!r.ok) return toast(r.erro, 'erro');
    toast(r.ajuste
      ? `Conferida. Estoque ajustado em ${r.ajuste > 0 ? '+' : ''}${r.ajuste}.`
      : 'Conferida. O estoque já batia.', 'ok');
    chkPintarProgresso(r.resumo);
    chkUltima = chkItem.id;
    if(r.conferidas){ chkFeitas = r.conferidas; chkPintarFeitas(); }
    $('#chkCartao').innerHTML = '';
    chkItem = null;
    carregarChecklist();
    $('#chkInput').focus();
    return;
  }

  /* --- foto --- */
  if(e.target.closest('#chkFoto') || e.target.id === 'chkBtnFoto'){
    if(!chkItem) return;
    const esc1 = await api('escolher_imagem');
    if(!esc1.ok) return toast(esc1.erro, 'erro');
    if(esc1.cancelado) return;
    toast('Enviando a foto…');
    const up = await api('foto_enviar', chkItem.id, esc1.arquivo);
    if(!up.ok) return toast(up.erro, 'erro');
    chkItem.foto = up.foto;
    chkPintarCartao(chkItem);
    toast('Foto salva. As três máquinas passam a ver.', 'ok');
    carregarChecklist();
    return;
  }

  /* --- registrar compra --- */
  if(e.target.id === 'chkBtnCompra'){
    if(!chkItem) return;
    const lotes = await api('lotes_listar');
    const opcoes = (lotes.ok ? lotes.lotes : []).map(l =>
      `<option value="${esc(l.nome)}">${esc(l.nome)} — ${esc(l.fornecedor || '')}</option>`).join('');
    $('#compraTitulo').textContent = chkItem.nome || chkItem.codigo;
    $('#compraLote').value = '';
    $('#compraLotes').innerHTML = opcoes;
    $('#compraFornecedor').value = '';
    $('#compraData').value = new Date().toISOString().slice(0,10);
    $('#compraQtd').value = chkItem.quantidade || 1;
    $('#compraPreco').value = '';
    abrirModal('overlayCompra');
    setTimeout(() => $('#compraLote').focus(), 80);
  }
});

$('#btnCompraSalvar')?.addEventListener('click', async (e) => {
  const b = e.currentTarget; b.disabled = true;
  const r = await api('compra_registrar', chkItem.id,
    $('#compraLote').value, $('#compraFornecedor').value, $('#compraData').value,
    $('#compraQtd').value, $('#compraPreco').value);
  b.disabled = false;
  if(!r.ok) return toast(r.erro, 'erro');
  $('#overlayCompra').classList.remove('aberto');
  toast('Compra registrada.', 'ok');
  chkBipar(chkItem.codigo);        // recarrega com custo e margem novos
});

/* ==========================================================================
   ATUALIZAÇÃO DO APLICATIVO

   São três computadores. Sem isto, cada correção custava três extrações de
   zip feitas à mão — e a chance de uma máquina ficar pra trás rodando versão
   velha, sem ninguém notar, só crescia.

   O app confere ao abrir e mostra um aviso discreto. Atualizar continua sendo
   decisão de quem está na frente da tela: ninguém quer o programa fechando
   sozinho no meio de uma venda.
   ========================================================================== */
let verInfo = null;
/* Uma vez por abertura do app. Fechar o aviso não o traz de volta na mesma
   sessão -- mas ele reaparece no próximo dia em que o app abrir, enquanto a
   versão nova não for instalada. */
let verAvisado = false;

async function carregarVersao(silencioso){
  const v = await api('versao_atual');
  if(v.ok){
    $('#verAtual').textContent = v.versao;
    $('#rodapeVersao').textContent = 'Estoque DS · ' + v.versao;
  }

  const r = await api('atualizacao_verificar');
  verInfo = r;

  const selo = $('#verSelo'), msg = $('#verMsg'), botao = $('#btnVerAtualizar');
  const pilula = $('#pillVersao'), notas = $('#verNotas');
  if(!selo) return;

  msg.className = 've-msg ver-msg';
  notas.hidden = true;
  botao.hidden = true;
  if(pilula) pilula.hidden = true;

  if(!r.ok){
    selo.className = 'sync-selo'; selo.textContent = 'sem conexão';
    msg.classList.add('erro');
    msg.textContent = 'Não consegui conferir: ' + (r.erro || 'erro desconhecido');
    return;
  }

  if(!r.tem_atualizacao){
    selo.className = 'sync-selo ligada'; selo.textContent = 'em dia';
    msg.textContent = r.versao
      ? 'É a versão mais nova publicada.'
      : 'Nenhuma versão publicada ainda no servidor.';
    return;
  }

  selo.className = 'sync-selo'; selo.style.background = 'var(--laranja)';
  selo.textContent = 'versão ' + r.versao;
  msg.classList.add('nova');
  msg.textContent = `Versão ${r.versao} disponível.` +
    (r.compilado ? '' : ' (só atualiza no aplicativo compilado)');
  botao.hidden = !r.compilado;
  if(pilula){ pilula.hidden = false; pilula.querySelector('.txt').textContent = 'Versão ' + r.versao; }
  if(r.notas){ notas.hidden = false; notas.textContent = r.notas; }

  if(!silencioso) toast('Versão ' + r.versao + ' disponível.', 'ok');

  /* O aviso de abertura só faz sentido no app compilado: em modo script não
     há executável para trocar. */
  if(r.compilado && !verAvisado){
    verAvisado = true;
    verAbrirAviso(r, v.versao);
  }
}

/* As notas vêm numa linha só do publicar.py. Cada mudança é separada por
   quebra de linha, ponto-e-vírgula ou " · " -- o que for, vira um item da
   lista. Assim quem publica escreve do jeito que preferir e a tela sempre
   mostra uma lista legível, não um parágrafo. */
function verNotasEmLista(texto){
  return String(texto || '')
    .split(/\r?\n|;|\s+·\s+/)
    .map(t => t.trim())
    .filter(Boolean);
}

function verAbrirAviso(r, versaoAtual){
  $('#verModalNum').textContent = r.versao || '—';
  $('#verModalAtual').textContent = versaoAtual || '—';

  const itens = verNotasEmLista(r.notas);
  const caixa = $('#verModalNotas');
  if(itens.length){
    caixa.className = 'ver-modal-notas';
    caixa.innerHTML = '<div class="t">O que mudou</div><ul>' +
      itens.map(t => `<li>${esc(t)}</li>`).join('') + '</ul>';
  }else{
    caixa.className = 'ver-modal-notas vazio';
    caixa.textContent = 'Esta versão foi publicada sem lista de mudanças.';
  }

  const b = $('#btnVerModalAtualizar');
  b.disabled = false;
  b.textContent = 'ATUALIZAR AGORA';
  $('#verModalRodape').className = 'ver-modal-rodape';
  $('#verModalRodape').textContent =
    'O aplicativo baixa, fecha e abre sozinho — uns 20 segundos. ' +
    'Seu estoque, suas senhas e seus backups não são tocados.';
  abrirModal('overlayVersao');
}

$('#btnVerConferir')?.addEventListener('click', async (e) => {
  const b = e.currentTarget, antes = b.textContent;
  b.disabled = true; b.textContent = 'Conferindo…';
  await carregarVersao(false);
  b.disabled = false; b.textContent = antes;
});

$('#pillVersao')?.addEventListener('click', () => irPara('config', 'ajustes'));

/* Um caminho só para instalar, usado pelo botão de Ajustes e pelo aviso de
   abertura. Duas cópias disso divergiriam no primeiro conserto. */
async function verInstalar(botao, escrever){
  botao.disabled = true;
  botao.textContent = 'BAIXANDO…';
  escrever('Baixando a versão nova. Não feche o aplicativo.', false);

  const r = await api('atualizacao_instalar');
  if(!r.ok){
    botao.disabled = false;
    botao.textContent = 'ATUALIZAR';
    escrever('Não deu certo: ' + r.erro, true);
    return;
  }
  botao.textContent = 'FECHANDO…';
  escrever('Pronto. O aplicativo vai fechar e abrir na versão nova.', false);
}

$('#btnVerAtualizar')?.addEventListener('click', (e) => {
  if(!confirm(
    `Atualizar para a versão ${verInfo?.versao}?\n\n` +
    `O aplicativo vai baixar, fechar e abrir sozinho — uns 20 segundos.\n` +
    `Seus dados não são tocados.`)) return;
  verInstalar(e.currentTarget, (texto, erro) => {
    $('#verMsg').className = 'ver-msg' + (erro ? ' erro' : '');
    $('#verMsg').textContent = texto;
  });
});

/* No aviso de abertura não há confirmação: o próprio aviso já é a pergunta,
   e o botão diz exatamente o que vai acontecer. */
$('#btnVerModalAtualizar')?.addEventListener('click', (e) => {
  verInstalar(e.currentTarget, (texto, erro) => {
    $('#verModalRodape').className = 'ver-modal-rodape' + (erro ? ' erro' : '');
    $('#verModalRodape').textContent = texto;
  });
});

/* ==========================================================================
   BAIXAS — dar baixa (venda ou acerto) e o histórico com valores

   A tela inteira gira em torno de uma pergunta só: isso foi venda ou foi
   conserto de contagem? As duas tiram peça do estoque; só a primeira é
   dinheiro. Por isso a escolha vem antes de bipar qualquer coisa, e muda a
   cor do painel — quem está no meio da operação vê em qual modo está sem
   precisar reler nada.
   ========================================================================== */
let bxTipo = 'venda';
let bxItens = [];            // {id, codigo, nome, preco, estoque, quantidade}
let bxMotivos = null;
let bxFiltro = {tipo: '', dias: 30};
let bxDetalheAberto = null;

async function bxMotivosCarregar(){
  if(bxMotivos) return bxMotivos;
  const r = await api('baixa_motivos');
  bxMotivos = r.ok ? r.motivos : {venda: [], ajuste: []};
  return bxMotivos;
}

async function bxPintarMotivos(){
  const m = await bxMotivosCarregar();
  const sel = $('#bxMotivo');
  if(!sel) return;
  sel.innerHTML = (m[bxTipo] || []).map(o =>
    `<option value="${esc(o.chave)}">${esc(o.rotulo)}</option>`).join('');
}

function bxTrocarTipo(t){
  if(t !== 'venda' && t !== 'ajuste') return;
  bxTipo = t;
  $$('#bxTipos .bx-tipo').forEach(b => b.classList.toggle('sel', b.dataset.tipo === t));
  $('#bxPainel').classList.toggle('modo-ajuste', t === 'ajuste');

  const venda = t === 'venda';
  $('#bxCab').textContent = venda ? 'Venda' : 'Acerto de estoque';
  const selo = $('#bxSelo');
  selo.textContent = venda ? 'entra no faturamento' : 'não é venda';
  selo.className = 'selo-estado ' + (venda ? 'selo-ok' : 'selo-frio');
  $('#bxDescontoBloco').hidden = !venda;
  $('#bxTotalRot').textContent = venda ? 'Total da venda' : 'Vão sair do estoque';
  $('#bxInput').placeholder = venda
    ? 'bipe a peça que o cliente levou'
    : 'bipe a peça que precisa sair da contagem';
  bxPintarMotivos();
  bxPintar();
}

/* Subtotal, desconto e total num lugar só — a tela, o comprovante e o que vai
   pro backend nunca podem calcular de jeitos diferentes. Ajuste não tem valor
   nenhum: preço de peça perdida não é receita negativa, é simplesmente nada. */
function bxContas(){
  const venda = bxTipo === 'venda';
  const subtotal = venda
    ? bxItens.reduce((s, it) => s + (+it.preco || 0) * it.quantidade, 0) : 0;
  const modo = $('#bxDescTipo')?.dataset.tipo || 'reais';
  const bruto = venda
    ? Math.max(0, parseFloat(($('#bxDesconto')?.value || '0').replace(',', '.')) || 0) : 0;
  const pedido = modo === 'porcento' ? subtotal * (bruto / 100) : bruto;
  const desconto = Math.min(pedido, subtotal);
  const pecas = bxItens.reduce((s, it) => s + it.quantidade, 0);
  return {venda, subtotal, desconto, total: subtotal - desconto, pecas, modo, bruto};
}

function bxPintar(){
  const lista = $('#bxLista');
  if(!lista) return;
  $('#bxVazio').style.display = bxItens.length ? 'none' : 'block';

  lista.innerHTML = bxItens.map((it, i) => {
    const falta = it.quantidade > it.estoque;
    return `
    <div class="bx-item" data-i="${i}">
      <div>
        <div class="nm">${esc(it.nome || '(sem nome)')}</div>
        <div class="cd">${esc(it.codigo)} · <b>tem ${it.estoque}</b>${
          falta ? ` <span class="estourou">— o sistema só tem ${it.estoque}</span>` : ''}</div>
      </div>
      <div class="bx-qtd">
        <button data-acao="menos" title="Menos um">−</button>
        <input type="number" min="1" value="${it.quantidade}" data-acao="qtd">
        <button data-acao="mais" title="Mais um">+</button>
      </div>
      <div class="preco">
        <input type="number" min="0" step="0.01" value="${(+it.preco || 0).toFixed(2)}"
               data-acao="preco" title="Preço cobrado por unidade">
      </div>
      <div class="val${(+it.preco || 0) ? '' : ' sem'}">${
        (+it.preco || 0) ? brl((+it.preco || 0) * it.quantidade) : 'sem preço'}</div>
      <button class="bx-tirar" data-acao="tirar" title="Tirar da lista">✕</button>
    </div>`;
  }).join('');

  const c = bxContas();
  $('#bxSubtotalLinha').hidden = !(c.venda && c.desconto > 0);
  $('#bxDescontoLinha').hidden = !(c.venda && c.desconto > 0);
  $('#bxSubtotal').textContent = brl(c.subtotal);
  $('#bxDescontoVal').textContent = '− ' + brl(c.desconto) +
    (c.modo === 'porcento' && c.bruto > 0 ? `  (${c.bruto}%)` : '');
  $('#bxTotal').textContent = c.venda ? brl(c.total) : plural(c.pecas, 'peça', 'peças');

  const b = $('#bxConfirmar');
  b.disabled = bxItens.length === 0;
  b.textContent = c.venda
    ? (c.total > 0 ? 'Registrar venda de ' + brl(c.total) : 'Registrar venda')
    : 'Registrar saída de ' + plural(c.pecas, 'peça', 'peças');
}

async function bxAdicionar(codigo){
  codigo = (codigo || '').trim();
  if(!codigo) return;
  $('#bxSugestoes')?.remove();

  const r = await api('baixa_bipar', codigo);
  if(!r.ok){ beep('erro'); return toast(r.erro, 'erro'); }

  if(!r.achou){
    /* Sem código bipado o dono digita nome de peça. Em vez de recusar, o app
       procura o que ele escreveu e deixa escolher — a alternativa seria
       obrigar a abrir a Consulta noutra aba só para descobrir o código. */
    const busca = await api('bip_buscar', codigo);
    const achados = (busca.itens || []).slice(0, 6);
    beep('erro');
    if(!achados.length){
      toast('Nenhuma peça com "' + codigo + '".', 'erro');
      return;
    }
    const box = document.createElement('div');
    box.className = 'bx-sugestoes';
    box.id = 'bxSugestoes';
    box.innerHTML = `<div class="bx-sug-cab">Não achei esse código — é alguma destas?</div>` +
      achados.map(it => `
        <div class="bx-sug" data-cod="${esc(it.codigo)}">
          <span><b>${esc(it.nome || '(sem nome)')}</b>
            <span class="cd">${esc(it.codigo)} · ${esc(it.categoria || '')}</span></span>
          <span class="cd">${it.quantidade} un.</span>
        </div>`).join('');
    $('#bxLista').before(box);
    return;
  }

  const it = r.item;
  const achado = bxItens.find(x => x.id === it.id);
  if(achado) achado.quantidade += 1;                 // bipou de novo = mais uma
  else bxItens.push({id: it.id, codigo: it.codigo, nome: it.nome,
                     preco: it.preco || 0, estoque: it.quantidade, quantidade: 1});

  beep(it.quantidade <= cfg.minimo ? 'alerta' : 'ok');
  bxPintar();
  const idx = bxItens.findIndex(x => x.id === it.id);
  const linha = $$('#bxLista .bx-item').find(el => +el.dataset.i === idx);
  if(linha){ linha.classList.add('nova'); linha.scrollIntoView({block: 'nearest', behavior: 'smooth'}); }
}

async function bxConfirmar(){
  if(!bxItens.length) return;
  const c = bxContas();
  const b = $('#bxConfirmar');
  b.disabled = true;

  const r = await api('baixa_confirmar', {
    tipo: bxTipo,
    motivo: $('#bxMotivo').value,
    observacao: $('#bxObs').value,
    desconto: c.desconto,
    itens: bxItens.map(it => ({id: it.id, quantidade: it.quantidade, preco: it.preco})),
  });

  if(!r.ok){ b.disabled = false; beep('erro'); return toast(r.erro, 'erro'); }

  bxComprovante(r);
  bxItens = [];
  $('#bxDesconto').value = 0;
  $('#bxObs').value = '';
  bxPintar();
  beep('ok');
  toast(bxTipo === 'venda' ? 'Venda registrada: ' + brl(r.total)
                           : 'Saída registrada.', 'ok');
  setTimeout(() => $('#bxInput').focus(), 60);
}

function bxComprovante(r){
  const venda = r.tipo === 'venda';
  const avisos = (r.avisos || []).length ? `
    <div class="avisos"><b>Atenção:</b> ${r.avisos.map(esc).join(' · ')}.
      O estoque foi zerado nessas peças — o que faltava não existia no sistema.</div>` : '';

  $('#bxComprovante').innerHTML = `
    <div class="bx-comprovante ${venda ? '' : 'ajuste'}">
      <h4>${venda ? 'Venda registrada' : 'Acerto registrado'} · ${esc(r.motivo_rotulo)}</h4>
      <div class="quando">baixa #${r.baixa_id} · ${esc(r.quando)}</div>
      <ul>
        ${r.linhas.map(L => `
          <li>
            <span>${L.quantidade}× ${esc(L.nome)}<br>
              <span class="quando">restam ${L.restam}</span></span>
            <span>${L.valor != null ? brl(L.valor) : '—'}</span>
          </li>`).join('')}
      </ul>
      <div class="fechamento">
        <span>${venda ? (r.desconto > 0 ? 'com desconto de ' + brl(r.desconto) : 'total')
                      : plural(r.pecas, 'peça saiu do estoque', 'peças saíram do estoque')}</span>
        ${venda ? `<b>${brl(r.total)}</b>` : ''}
      </div>
      ${avisos}
      <div class="linha-acoes">
        <button class="btn btn-borda btn-p" data-estornar="${r.baixa_id}">Desfazer esta baixa</button>
        <button class="btn btn-borda btn-p" data-fechar-comprovante>Fechar</button>
      </div>
    </div>`;
}

/* ---------------------------------------------------------------- eventos */
$('#bxTipos')?.addEventListener('click', e => {
  const b = e.target.closest('.bx-tipo');
  if(b) bxTrocarTipo(b.dataset.tipo);
});

$('#bxInput')?.addEventListener('keydown', e => {
  if(e.key !== 'Enter') return;
  e.preventDefault();
  const v = e.target.value;
  e.target.value = '';
  bxAdicionar(v);
});

$('#bxLista')?.addEventListener('click', e => {
  const b = e.target.closest('[data-acao]');
  if(!b) return;
  const i = +b.closest('.bx-item').dataset.i;
  const acao = b.dataset.acao;
  if(acao === 'mais')  bxItens[i].quantidade += 1;
  if(acao === 'menos') bxItens[i].quantidade = Math.max(1, bxItens[i].quantidade - 1);
  if(acao === 'tirar') bxItens.splice(i, 1);
  if(['mais', 'menos', 'tirar'].includes(acao)) bxPintar();
});

$('#bxLista')?.addEventListener('input', e => {
  const campo = e.target.closest('[data-acao]');
  if(!campo) return;
  const i = +campo.closest('.bx-item').dataset.i;
  if(campo.dataset.acao === 'qtd')
    bxItens[i].quantidade = Math.max(1, parseInt(campo.value) || 1);
  if(campo.dataset.acao === 'preco')
    bxItens[i].preco = Math.max(0, parseFloat(String(campo.value).replace(',', '.')) || 0);
  /* Só os números do rodapé são repintados: repintar a lista inteira tiraria
     o cursor de dentro do campo que a pessoa ainda está digitando. */
  const linha = $$('#bxLista .bx-item')[i];
  const v = linha?.querySelector('.val');
  if(v){
    const it = bxItens[i];
    v.textContent = (+it.preco || 0) ? brl((+it.preco || 0) * it.quantidade) : 'sem preço';
    v.className = 'val' + ((+it.preco || 0) ? '' : ' sem');
  }
  const c = bxContas();
  $('#bxSubtotalLinha').hidden = !(c.venda && c.desconto > 0);
  $('#bxDescontoLinha').hidden = !(c.venda && c.desconto > 0);
  $('#bxSubtotal').textContent = brl(c.subtotal);
  $('#bxTotal').textContent = c.venda ? brl(c.total) : plural(c.pecas, 'peça', 'peças');
  $('#bxConfirmar').textContent = c.venda
    ? (c.total > 0 ? 'Registrar venda de ' + brl(c.total) : 'Registrar venda')
    : 'Registrar saída de ' + plural(c.pecas, 'peça', 'peças');
});

document.addEventListener('click', e => {
  const sug = e.target.closest('#bxSugestoes .bx-sug');
  if(sug){ $('#bxSugestoes').remove(); bxAdicionar(sug.dataset.cod); }
});

$('#bxDesconto')?.addEventListener('input', bxPintar);
$('#bxDescTipo')?.addEventListener('click', e => {
  const b = e.currentTarget;
  b.dataset.tipo = b.dataset.tipo === 'reais' ? 'porcento' : 'reais';
  b.textContent = b.dataset.tipo === 'reais' ? 'R$' : '%';
  bxPintar();
});

$('#bxConfirmar')?.addEventListener('click', bxConfirmar);

$('#bxComprovante')?.addEventListener('click', async e => {
  if(e.target.closest('[data-fechar-comprovante]')){
    $('#bxComprovante').innerHTML = '';
    return;
  }
  const est = e.target.closest('[data-estornar]');
  if(est) bxEstornar(+est.dataset.estornar);
});

/* ------------------------------------------------------------- histórico */
async function carregarBaixas(){
  const [res, lst] = await Promise.all([
    api('baixas_resumo'),
    api('baixas_listar', bxFiltro.dias, bxFiltro.tipo, 200),
  ]);

  if(res.ok){
    const R = res.resumo;
    const por = (chave, elValor, elObs) => {
      const p = R[chave];
      $(elValor).textContent = brl(p.valor);
      $(elObs).textContent =
        `${plural(p.pecas_venda, 'peça vendida', 'peças vendidas')} em ` +
        `${plural(p.vendas, 'venda', 'vendas')}` +
        (p.pecas_ajuste ? ` · ${plural(p.pecas_ajuste, 'peça ajustada', 'peças ajustadas')}` : '');
    };
    por('hoje',   '#bxVHoje',   '#bxOHoje');
    por('semana', '#bxVSemana', '#bxOSemana');
    por('mes',    '#bxVMes',    '#bxOMes');
    $('#bxTicket').textContent = brl(R.mes.ticket);
    $('#bxOTicket').textContent = R.mes.desconto > 0
      ? brl(R.mes.desconto) + ' dados em desconto no período' : 'por venda registrada';

    /* Venda que veio do site ou de outra máquina não traz o preço praticado.
       Em vez de estimar, o app conta as unidades e diz que elas estão fora
       do faturamento — número faltando com aviso é melhor que número chutado. */
    $('#bxAvisoValor').innerHTML = R.mes.sem_valor ? `
      <div class="bx-nota">
        <span class="ico-aviso">${ICO.aviso}</span>
        <div><b>${plural(R.mes.sem_valor, 'unidade vendida sem valor', 'unidades vendidas sem valor')} nos últimos 30 dias</b>
          Saíram por venda no site, em outro computador ou antes desta versão do app —
          o preço cobrado não veio junto, então elas não entram nos valores acima.</div>
      </div>` : '';

    const top = R.top || [];
    $('#bxPainelTop').style.display = top.length ? 'block' : 'none';
    $('#tbodyTopVendas').innerHTML = top.map(t => `
      <tr>
        <td>${esc(t.nome)}</td>
        <td class="num">${esc(t.codigo)}</td>
        <td class="num">${t.unidades}</td>
        <td class="num" style="color:var(--laranja)">${brl(t.valor)}</td>
      </tr>`).join('');
  }

  if(!lst.ok) return toast(lst.erro, 'erro');
  const B = lst.baixas || [];
  $('#bxContador').textContent = plural(B.length, 'baixa', 'baixas');
  $('#bxVazioLista').style.display = B.length ? 'none' : 'block';

  $('#tbodyBaixas').innerHTML = B.map(b => {
    const venda = b.tipo === 'venda';
    const cancelada = +b.cancelada === 1;
    return `
    <tr class="${cancelada ? 'bx-linha-cancelada' : ''}" data-b="${b.id}">
      <td class="num" style="white-space:nowrap">${esc(b.criado_em || '')}</td>
      <td><span class="selo-estado ${venda ? 'selo-ok' : 'selo-frio'}">${venda ? 'venda' : 'ajuste'}</span></td>
      <td>${esc(b.motivo_rotulo)}${cancelada ? ' <i>(estornada)</i>' : ''}</td>
      <td class="num">${b.pecas}</td>
      <td class="num" style="color:${venda ? 'var(--laranja)' : 'var(--fg-tenue)'}">${
        venda ? brl(b.total) : '—'}</td>
      <td style="color:var(--fg-fraco)">${esc({aba: 'aba Baixas', balcao: 'balcão', popup: 'bipador'}[b.origem] || b.origem || '')}${
        /* Venda feita em outro computador: dizer de onde veio evita a
           pergunta "de quem é essa venda que eu não fiz?" */
        b.dispositivo ? ' <span style="color:var(--fg-tenue);font-size:11.5px">· outro computador</span>' : ''}</td>
      <td style="text-align:right;white-space:nowrap">
        <button class="btn btn-borda btn-p" data-ver="${b.id}">${bxDetalheAberto === b.id ? 'Fechar' : 'Ver'}</button>
        ${cancelada || b.dispositivo ? '' : `<button class="btn btn-perigo btn-p" data-estorna="${b.id}">Desfazer</button>`}
      </td>
    </tr>
    ${bxDetalheAberto === b.id ? `<tr class="bx-detalhe-linha"><td colspan="7">
       <div class="bx-detalhe" id="bxDetalhe${b.id}">carregando…</div></td></tr>` : ''}`;
  }).join('');

  if(bxDetalheAberto) bxPintarDetalhe(bxDetalheAberto);
}

async function bxPintarDetalhe(id){
  const alvo = $('#bxDetalhe' + id);
  if(!alvo) return;
  const r = await api('baixa_detalhe', id);
  if(!r.ok){ alvo.textContent = r.erro; return; }
  const b = r.baixa;
  alvo.innerHTML = b.itens.map(i => `
    <div class="it">
      <span>${esc(i.nome || i.codigo)} <span class="cd mono">${esc(i.codigo)}</span></span>
      <span>${-i.delta} un.${i.valor_total != null ? ' · ' + brl(i.valor_total) : ''}
        · saldo ${i.saldo}</span>
    </div>`).join('') +
    (b.observacao ? `<div class="obs">“${esc(b.observacao)}”</div>` : '') +
    (b.desconto > 0 ? `<div class="obs">desconto de ${brl(b.desconto)} sobre ${brl(b.subtotal)}</div>` : '');
}

function bxEstornar(id){
  confirmar('Desfazer a baixa #' + id + '?',
    'As peças voltam para o estoque e o valor sai do faturamento. A baixa não é apagada: ' +
    'ela fica marcada como estornada, e a devolução vira movimento no histórico (e sobe para o site).',
    async () => {
      const r = await api('baixa_estornar', id);
      if(!r.ok) return toast(r.erro, 'erro');
      toast(plural(r.devolvidas, 'peça devolveu', 'peças devolveram') + ' ao estoque.', 'ok');
      $('#bxComprovante').innerHTML = '';
      if(abaAtual === 'baixa-historico') carregarBaixas();
    }, 'Desfazer');
}

$('#tbodyBaixas')?.addEventListener('click', e => {
  const ver = e.target.closest('[data-ver]');
  if(ver){
    const id = +ver.dataset.ver;
    bxDetalheAberto = bxDetalheAberto === id ? null : id;
    carregarBaixas();
    return;
  }
  const est = e.target.closest('[data-estorna]');
  if(est) bxEstornar(+est.dataset.estorna);
});

$('#bxFiltroTipo')?.addEventListener('click', e => {
  const o = e.target.closest('.opcao');
  if(!o) return;
  bxFiltro.tipo = o.dataset.f;
  $$('#bxFiltroTipo .opcao').forEach(x => x.classList.toggle('sel', x === o));
  carregarBaixas();
});

$('#bxFiltroDias')?.addEventListener('click', e => {
  const o = e.target.closest('.opcao');
  if(!o) return;
  bxFiltro.dias = +o.dataset.d;
  $$('#bxFiltroDias .opcao').forEach(x => x.classList.toggle('sel', x === o));
  carregarBaixas();
});


/* ==========================================================================
   BUSCA POR VEÍCULO

   Marca, modelo e ano são obrigatórios; motor é opcional. O mesmo componente
   roda no balcão (mostra o PREÇO DE VENDA e deixa pôr na venda) e no
   administrador (mostra o CUSTO): quem decide o que cada tela recebe é o
   Python, não este arquivo -- o balcão nunca recebe custo, e o administrador
   nunca recebe preço de venda.
   ========================================================================== */
let veicOpcoes = null;

async function carregarOpcoesVeiculo(forcar){
  if(veicOpcoes && !forcar) return veicOpcoes;
  const r = await api('veiculo_opcoes');
  veicOpcoes = r.ok ? r.marcas : (veicOpcoes || {});
  return veicOpcoes;
}

const APELIDO_MARCA = {vw:'Volkswagen', gm:'Chevrolet', chevy:'Chevrolet', mercedes:'Mercedes-Benz', citroen:'Citroën'};

/* O que a pessoa digitou no campo Marca, virado no nome que o catálogo usa. */
function marcaCanonica(texto, marcas){
  const n = semAcento(texto).trim();
  if(!n) return '';
  if(APELIDO_MARCA[n] && marcas[APELIDO_MARCA[n]]) return APELIDO_MARCA[n];
  return Object.keys(marcas).find(m => semAcento(m).trim() === n) || '';
}

function selosEstoque(qtd, minimo){
  qtd = +qtd || 0;
  if(qtd <= 0) return '<span class="selo-estado selo-perigo">Sem estoque</span>';
  const limite = +minimo > 0 ? +minimo : cfg.minimo;
  if(qtd <= limite) return `<span class="selo-estado selo-alerta">${qtd} em estoque · acabando</span>`;
  return `<span class="selo-estado selo-ok">${qtd} em estoque</span>`;
}

const fotoOuIcone = (p, classe) => p.foto
  ? `<img class="${classe}" src="${esc(p.foto)}" alt="" loading="lazy">`
  : `<span class="${classe} sem">${ICO.camera}</span>`;

/* Sem internet a foto não abre: troca pelo ícone em vez de mostrar imagem quebrada. */
function fotosQuebradas(raiz){
  raiz.querySelectorAll('img').forEach(img => img.addEventListener('error', () => {
    const vazio = document.createElement('span');
    vazio.className = img.className + ' sem';
    vazio.innerHTML = ICO.camera;
    img.replaceWith(vazio);
  }, {once:true}));
}

/* ---------------------------------------------------------- sugestões
   O <datalist> do navegador abre uma caixinha sem estilo, sem destaque e sem
   rolagem decente. Esta é a mesma ideia -- sugerir enquanto se digita -- com
   teclado completo (setas, Enter, Esc) e o visual do resto do app. */
function criarCombo(input, obterOpcoes, aoEscolher){
  const caixa = document.createElement('div');
  caixa.className = 'cb';
  input.parentNode.insertBefore(caixa, input);
  caixa.appendChild(input);

  const seta = document.createElement('button');
  seta.type = 'button'; seta.tabIndex = -1; seta.className = 'cb-seta';
  seta.setAttribute('aria-label', 'Mostrar sugestões');
  seta.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>';

  const lista = document.createElement('ul');
  lista.className = 'cb-lista'; lista.id = input.id + '-lista';
  lista.setAttribute('role', 'listbox'); lista.hidden = true;
  caixa.append(seta, lista);

  input.setAttribute('role', 'combobox');
  input.setAttribute('aria-autocomplete', 'list');
  input.setAttribute('aria-expanded', 'false');
  input.setAttribute('aria-controls', lista.id);

  let itens = [], ativo = -1, escolhendo = false;

  const filtrar = (todas, tudo) => {
    const q = semAcento(input.value).trim();
    if(tudo || !q) return todas.slice(0, 80);
    const comeca = [], contem = [];
    todas.forEach(o => {
      const n = semAcento(o);
      if(n.startsWith(q)) comeca.push(o);
      else if(n.split(/[\s\-/]+/).some(p => p.startsWith(q)) || n.includes(q)) contem.push(o);
    });
    return [...comeca, ...contem].slice(0, 80);
  };

  function pintar(){
    const q = semAcento(input.value).trim();
    lista.innerHTML = itens.map((o, i) => {
      const n = semAcento(o);
      const destaque = q && n.startsWith(q)
        ? `<b>${esc(o.slice(0, q.length))}</b>${esc(o.slice(q.length))}` : esc(o);
      return `<li role="option" id="${lista.id}-${i}" data-i="${i}" aria-selected="${i === ativo}"
                  class="${i === ativo ? 'ativo' : ''}">${destaque}</li>`;
    }).join('');
    if(ativo >= 0){
      input.setAttribute('aria-activedescendant', `${lista.id}-${ativo}`);
      lista.children[ativo]?.scrollIntoView({block:'nearest'});
    }else input.removeAttribute('aria-activedescendant');
  }

  function abrir(tudo){
    itens = filtrar(obterOpcoes(), tudo);
    if(!itens.length) return fechar();
    ativo = -1; pintar();
    lista.hidden = false; input.setAttribute('aria-expanded', 'true');
  }
  function fechar(){
    lista.hidden = true; ativo = -1;
    input.setAttribute('aria-expanded', 'false');
    input.removeAttribute('aria-activedescendant');
  }
  function escolher(i){
    if(i < 0 || i >= itens.length) return;
    input.value = itens[i];
    fechar();
    escolhendo = true;
    input.dispatchEvent(new Event('input', {bubbles:true}));
    escolhendo = false;
    aoEscolher && aoEscolher(itens[i]);
  }

  /* Só abre quando a pessoa está digitando NESTE campo. Escolher uma sugestão
     dispara um 'input' (para o resto da tela reagir), e sem esta guarda a
     lista reabriria logo depois de fechar. */
  input.addEventListener('input', () => { if(document.activeElement === input && !escolhendo) abrir(false); });
  input.addEventListener('focus', () => { if(!input.value.trim()) abrir(true); });
  input.addEventListener('blur', fechar);
  input.addEventListener('keydown', e => {
    const aberta = !lista.hidden;
    if(e.key === 'ArrowDown'){
      e.preventDefault();
      if(!aberta) return abrir(!input.value.trim());
      ativo = (ativo + 1) % itens.length; pintar();
    }else if(e.key === 'ArrowUp' && aberta){
      e.preventDefault();
      ativo = (ativo - 1 + itens.length) % itens.length; pintar();
    }else if(e.key === 'Enter' && aberta && ativo >= 0){
      e.preventDefault(); escolher(ativo);
    }else if(e.key === 'Escape' && aberta){
      e.preventDefault(); e.stopPropagation(); fechar();
    }
  });
  /* mousedown e não click: o click chegaria depois do blur, e a lista já teria fechado */
  lista.addEventListener('mousedown', e => {
    const li = e.target.closest('li');
    if(li){ e.preventDefault(); escolher(+li.dataset.i); }
  });
  seta.addEventListener('mousedown', e => {
    e.preventDefault(); input.focus();
    lista.hidden ? abrir(true) : fechar();
  });
  return {fechar};
}

/* ---------------------------------------------------------- o formulário */
function montarBuscaVeiculo(raiz, modo){
  const idm = 'vb-' + modo;
  raiz.innerHTML = `
    <form class="vb-form" autocomplete="off" novalidate>
      <div class="campo">
        <label for="${idm}-marca">Marca</label>
        <input id="${idm}-marca" placeholder="Ex.: Fiat" spellcheck="false">
      </div>
      <div class="campo">
        <label for="${idm}-modelo">Modelo</label>
        <input id="${idm}-modelo" placeholder="Ex.: Palio" spellcheck="false">
      </div>
      <div class="campo vb-ano">
        <label for="${idm}-ano">Ano</label>
        <input id="${idm}-ano" type="number" inputmode="numeric" min="1950" max="2035" placeholder="2012">
      </div>
      <div class="campo">
        <label for="${idm}-motor">Motor <span class="vb-opc">opcional</span></label>
        <input id="${idm}-motor" placeholder="Ex.: 1.0 ou 1.6 16V" spellcheck="false">
      </div>
      <div class="vb-acoes">
        <button class="btn btn-laranja" type="submit">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/></svg>
          Buscar
        </button>
        <button class="btn btn-borda" type="button" data-limpar>Limpar</button>
      </div>
    </form>
    <p class="vb-erro" role="alert" hidden></p>
    <div class="vb-resultado" aria-live="polite"></div>`;

  const $c = s => raiz.querySelector(s);
  const campo = {
    marca:  $c(`#${idm}-marca`),  modelo: $c(`#${idm}-modelo`),
    ano:    $c(`#${idm}-ano`),    motor:  $c(`#${idm}-motor`),
  };
  const msg = $c('.vb-erro'), saida = $c('.vb-resultado');
  let ultima = null, ultimoRes = null;

  const marcaAtual = () => marcaCanonica(campo.marca.value, veicOpcoes || {});
  criarCombo(campo.marca, () => Object.keys(veicOpcoes || {}), () => campo.modelo.focus());
  criarCombo(campo.modelo, () => (veicOpcoes || {})[marcaAtual()] || [], () => campo.ano.focus());

  const dica = () => saida.innerHTML = `
    <div class="vb-vazio">
      <div class="vb-vazio-icone">${ICO.carro}</div>
      <b>Qual é o carro do cliente?</b>
      <span>Preencha marca, modelo e ano. Se souber o motor, ele ajuda a separar as peças.</span>
    </div>`;
  dica();

  const erro = (texto, alvo) => {
    msg.textContent = texto; msg.hidden = !texto;
    Object.values(campo).forEach(c => c.removeAttribute('aria-invalid'));
    if(alvo){ alvo.setAttribute('aria-invalid', 'true'); alvo.focus(); }
  };

  const naVenda = id => vendaItens.find(x => x.id === id);

  const cartao = p => {
    const valor = modo === 'adm'
      ? (p.custo > 0
          ? `<b class="vb-valor">${brl(p.custo)}</b><span class="vb-rot">${p.custo_estimado ? 'custo estimado' : 'custo'}</span>`
          : `<b class="vb-valor sem">sem custo</b>`)
      : (p.preco > 0
          ? `<b class="vb-valor">${brl(p.preco)}</b><span class="vb-rot">preço de venda</span>`
          : `<b class="vb-valor sem">sem preço</b>`);
    const nela = modo === 'vendas' ? naVenda(p.id) : null;
    const semMais = (+p.quantidade || 0) <= 0 || (nela && nela.quantidade >= p.quantidade);
    return `
      <div class="vb-card${nela ? ' na-venda' : ''}" data-id="${p.id}">
        <button type="button" class="vb-abrir" aria-label="Ver detalhes de ${esc(p.nome)}">
          ${fotoOuIcone(p, 'vb-thumb')}
          <span class="vb-info">
            <span class="vb-nome">${esc(p.nome)}</span>
            <span class="vb-cat">${esc(p.categoria)} · <span class="mono">${esc(p.codigo)}</span></span>
            <span class="vb-serve">Serve: ${esc(p.serve)}</span>
          </span>
          <span class="vb-num">${valor}${selosEstoque(p.quantidade, p.minimo)}</span>
        </button>
        ${modo === 'vendas' ? `
          <button type="button" class="vb-add${nela ? ' ja' : ''}" data-add="${p.id}" ${semMais ? 'disabled' : ''}
                  aria-label="${(+p.quantidade || 0) <= 0 ? 'Sem estoque: ' : nela ? (semMais ? 'Todo o estoque já está na venda: ' : 'Mais uma unidade de ') : 'Adicionar à venda: '}${esc(p.nome)}">
            ${(+p.quantidade || 0) <= 0 ? '<span>Sem<br>estoque</span>'
              : nela ? `<b>${nela.quantidade}</b><span>${semMais ? 'máximo' : 'na venda'}</span>`
              : `<span class="vb-add-mais">+</span><span>Venda</span>`}
          </button>` : ''}
      </div>`;
  };

  function pintar(){
    if(!ultimoRes) return;
    const res = ultimoRes, q = ultima;
    const carro = `${res.marca} ${q.modelo} ${q.ano}` + (q.motor ? ` · motor ${q.motor}` : '');
    let html;
    if(!res.total){
      html = `
        <div class="vb-vazio">
          <div class="vb-vazio-icone">${ICO.carro}</div>
          <b>Nenhuma peça cadastrada para ${esc(carro)}</b>
          <span>Confira o ano e o nome do modelo${q.motor ? ', ou tire o motor da busca' : ''}.
            Só aparece peça que diz marca, modelo e ano.</span>
        </div>`;
    }else{
      html = `
        <div class="vb-resumo">
          <b>${plural(res.total, 'peça serve', 'peças servem')}</b> em ${esc(carro)}
          ${q.motor ? '<small>Peças que não falam de motor aparecem junto, depois das que confirmam.</small>' : ''}
        </div>
        <div class="vb-lista">${res.certas.map(cartao).join('')}</div>
        ${res.total > res.certas.length ? `<p class="vb-mais">Mostrando as primeiras ${res.certas.length}. Acrescente o motor para afinar a busca.</p>` : ''}`;
    }
    if(res.total_sem_ano){
      const aberto = saida.querySelector('.vb-semano')?.open ? ' open' : '';
      html += `
        <details class="vb-semano"${aberto}>
          <summary>${plural(res.total_sem_ano, 'peça cita', 'peças citam')} ${esc(q.modelo)} sem dizer o ano</summary>
          <p>Estas não entram na lista de cima porque a ficha não informa o ano. Vale conferir no catálogo.</p>
          <div class="vb-lista">${res.sem_ano.map(cartao).join('')}</div>
        </details>`;
    }
    saida.innerHTML = html;
    fotosQuebradas(saida);
  }

  async function buscar(silencioso){
    const q = {marca: campo.marca.value.trim(), modelo: campo.modelo.value.trim(),
               ano: campo.ano.value.trim(), motor: campo.motor.value.trim()};
    if(!q.marca)  return erro('Escolha a marca.', campo.marca);
    if(!q.modelo) return erro('Digite o modelo.', campo.modelo);
    if(!/^\d{4}$/.test(q.ano)) return erro('Digite o ano com 4 números, por exemplo 2012.', campo.ano);
    erro('');
    if(!silencioso) saida.innerHTML = '<div class="vb-vazio"><span>Buscando…</span></div>';

    const r = await api('veiculo_buscar', q.marca, q.modelo, q.ano, q.motor, modo);
    if(!r.ok){ saida.innerHTML = ''; ultimoRes = null; return erro(r.erro || 'Não consegui buscar.'); }
    ultima = q; ultimoRes = r;
    pintar();
  }

  $c('.vb-form').addEventListener('submit', e => { e.preventDefault(); buscar(false); });
  $c('[data-limpar]').addEventListener('click', () => {
    Object.values(campo).forEach(c => c.value = '');
    ultima = ultimoRes = null; erro(''); dica(); campo.marca.focus();
  });

  const achar = id => [...(ultimoRes?.certas || []), ...(ultimoRes?.sem_ano || [])].find(p => p.id === id);

  saida.addEventListener('click', e => {
    const add = e.target.closest('[data-add]');
    if(add){
      const p = achar(+add.dataset.add);
      if(p) vendaColocar(p, 1, 0, false);
      return;
    }
    const abrirEl = e.target.closest('.vb-abrir');
    if(abrirEl){
      const cartaoEl = abrirEl.closest('.vb-card');
      abrirPeca(+cartaoEl.dataset.id, modo, () => { if(ultima) buscar(true); }, abrirEl);
    }
  });

  return {
    focar(){
      carregarOpcoesVeiculo(true);
      setTimeout(() => campo.marca.focus(), 60);
    },
    refrescar(){ if(ultima) buscar(true); },
    repintar: pintar,
  };
}

/* --------------------------------------------------- popup quadrado da peça */
let pecaEstado = null;

async function abrirPeca(id, modo, aoMudar, origem){
  pecaEstado = {id, modo, aoMudar, origem: origem || document.activeElement, editando: false, item: null};
  $('#pecaCaixa').innerHTML = '<div class="peca-carregando">Carregando…</div>';
  abrirModal('overlayPeca');
  const r = await api('peca_ficha', id, modo);
  if(!r.ok){ fecharModal('overlayPeca'); return toast(r.erro || 'Não consegui abrir a peça.', 'erro'); }
  pecaEstado.item = r.item;
  pecaPintar();
}

const aNumero = t => parseFloat(String(t ?? '').replace(',', '.')) || 0;
const limitar = (v, a, b) => Math.min(b, Math.max(a, v));

/* O total do que está no popup: quantidade × preço, menos o desconto em %.
   A quantidade nunca passa do estoque; `cortar` devolve o número certo para o
   campo (digitar 12 onde só há 2 vira 2 na hora, em vez de esperar o clique). */
function pecaRecalcular(cortar){
  if(!pecaEstado?.item || pecaEstado.modo !== 'vendas') return;
  const it = pecaEstado.item, max = +it.quantidade || 0;
  let qtd = Math.max(1, parseInt($('#pecaQtd').value, 10) || 1);
  const passou = max > 0 && qtd > max;
  if(passou){ qtd = max; if(cortar) $('#pecaQtd').value = max; }
  const desc = limitar(aNumero($('#pecaDesc').value), 0, 100);
  const bruto = (+it.preco || 0) * qtd, abate = bruto * desc / 100;
  $('#pecaTotal').textContent = brlv(bruto - abate);
  $('#pecaTotalSub').textContent = abate > 0 ? `${brlv(bruto)} − ${brlv(abate)}` : (qtd > 1 ? `${qtd} × ${brlv(it.preco)}` : '');

  const aviso = $('#pecaAviso');
  let texto = '';
  if(max <= 0) texto = 'Sem estoque no sistema. Avise quem cuida do estoque para corrigir a contagem.';
  else if(passou) texto = `Só há ${max} em estoque.`;
  else if(qtd === max && max > 1) texto = `Máximo: ${max} em estoque.`;
  aviso.hidden = !texto; aviso.textContent = texto;

  $('#pecaMais').disabled = max <= 0 || qtd >= max;
  $('#pecaQtd').disabled = max <= 0;
  const add = $('#pecaAdicionar'); if(add) add.disabled = max <= 0;
  $$('#pecaCaixa [data-pct]').forEach(b => b.setAttribute('aria-pressed', String(desc === +b.dataset.pct)));
}

function pecaRodapeVendas(it){
  const nela = vendaItens.find(x => x.id === it.id);
  const qtd = nela ? nela.quantidade : 1, desc = nela ? (+nela.desc || 0) : 0;
  return `
    <div class="pv-topo">
      <div><span class="vb-rotulo">Preço de venda</span>
        <b class="peca-preco ${it.preco > 0 ? '' : 'sem'}">${it.preco > 0 ? brl(it.preco) : 'sem preço'}</b></div>
      <div class="pv-estoque">${selosEstoque(it.quantidade, it.minimo)}</div>
    </div>
    <div class="pv-controles">
      <div class="campo"><span class="vb-rotulo" id="pecaQtdRot">Quantidade</span>
        <div class="peca-passo" role="group" aria-labelledby="pecaQtdRot">
          <button type="button" data-d="-1" aria-label="Tirar uma unidade">−</button>
          <input id="pecaQtd" type="number" min="1" max="${Math.max(1, it.quantidade)}" step="1" inputmode="numeric" value="${qtd}" aria-label="Quantidade">
          <button type="button" id="pecaMais" data-d="1" aria-label="Pôr uma unidade">+</button>
        </div></div>
      <div class="campo"><span class="vb-rotulo" id="pecaDescRot">Desconto</span>
        <div class="pv-pct">
          <input id="pecaDesc" type="number" min="0" max="100" step="0.5" inputmode="decimal"
                 value="${desc || ''}" placeholder="0" aria-labelledby="pecaDescRot"><span>%</span>
          <div class="pv-chips" role="group" aria-label="Descontos rápidos">
            <button type="button" data-pct="5">5</button><button type="button" data-pct="10">10</button><button type="button" data-pct="15">15</button>
          </div>
        </div></div>
      <div class="pv-total"><span class="vb-rotulo">Total</span>
        <b id="pecaTotal">R$ 0,00</b><small id="pecaTotalSub"></small></div>
    </div>
    <p class="pv-aviso" id="pecaAviso" role="status" hidden></p>
    <div class="pv-acoes">
      ${nela ? '<button class="btn btn-borda" id="pecaTirar" type="button">Tirar da venda</button>' : ''}
      <button class="btn btn-laranja" id="pecaAdicionar" type="button"
              ${it.preco > 0 ? '' : 'title="Sem preço cadastrado: a venda entra com valor zero"'}>
        ${it.quantidade <= 0 ? 'Sem estoque' : nela ? 'Atualizar na venda' : 'Adicionar à venda'}
      </button>
    </div>`;
}

function pecaPintar(){
  const {item: it, modo, editando} = pecaEstado;
  const adm = modo === 'adm';

  const foto = it.foto
    ? `<img src="${esc(it.foto)}" alt="Foto de ${esc(it.nome)}">`
    : `<span class="peca-semfoto">${ICO.camera}<span>Sem foto ainda</span></span>`;

  const textos = editando ? `
      <label class="campo"><span class="vb-rotulo">Descrição curta</span>
        <textarea id="pecaDescEdit" rows="3" placeholder="Uma frase: para que serve a peça">${esc(it.descricao)}</textarea></label>
      <label class="campo"><span class="vb-rotulo">Ficha técnica</span>
        <textarea id="pecaFichaEdit" rows="4" placeholder="Medidas, material, normas… (opcional)">${esc(it.ficha)}</textarea></label>
      <div class="peca-linha">
        <button class="btn btn-laranja btn-p" id="pecaTextoSalvar" type="button">Salvar textos</button>
        <button class="btn btn-borda btn-p" id="pecaTextoCancelar" type="button">Cancelar</button>
      </div>` : `
      <p class="peca-desc ${it.descricao ? '' : 'vazia'}">${it.descricao ? esc(it.descricao) : 'Esta peça ainda não tem descrição curta.'}</p>
      ${it.ficha ? `<div class="peca-ficha"><span class="vb-rotulo">Ficha técnica</span><div>${esc(it.ficha)}</div></div>` : ''}
      ${adm ? `<button class="peca-editar" id="pecaTextoEditar" type="button">Editar descrição e ficha técnica</button>` : ''}`;

  const rodape = adm ? `
      <div class="peca-edit">
        <label class="campo"><span class="vb-rotulo">Custo (R$)${it.custo_estimado ? ' · estimado' : ''}</span>
          <input id="pecaCusto" inputmode="decimal" value="${(+it.custo || 0).toFixed(2).replace('.', ',')}"></label>
        <div class="campo"><span class="vb-rotulo" id="pecaQtdRot">Quantidade</span>
          <div class="peca-passo" role="group" aria-labelledby="pecaQtdRot">
            <button type="button" data-d="-1" aria-label="Tirar uma unidade">−</button>
            <input id="pecaQtd" type="number" min="0" step="1" inputmode="numeric" value="${it.quantidade}" aria-label="Quantidade em estoque">
            <button type="button" data-d="1" aria-label="Pôr uma unidade">+</button>
          </div></div>
        <button class="btn btn-laranja" id="pecaSalvar" type="button">Salvar</button>
      </div>` : pecaRodapeVendas(it);

  $('#pecaCaixa').className = 'peca-pop ' + (adm ? 'adm' : 'vendas');
  $('#pecaCaixa').innerHTML = `
    <button class="peca-x" type="button" data-fechar="overlayPeca" aria-label="Fechar">✕</button>
    <div class="peca-foto">${foto}
      ${adm ? `<button class="peca-trocar" id="pecaFotoBtn" type="button">${ICO.camera} ${it.foto ? 'Trocar foto' : 'Adicionar foto'}</button>` : ''}
    </div>
    <div class="peca-corpo">
      <span class="peca-cat">${esc(it.categoria)} · <span class="mono">${esc(it.codigo)}</span></span>
      <h3 class="peca-nome" id="pecaTitulo">${esc(it.nome)}</h3>
      ${textos}
    </div>
    <div class="peca-rodape">${rodape}</div>`;
  fotosQuebradas($('#pecaCaixa'));
  pecaRecalcular(true);
  $('#pecaCaixa .peca-x')?.focus();
}

function fecharPeca(){
  fecharModal('overlayPeca');
  const origem = pecaEstado?.origem;
  pecaEstado = null;
  if(origem && document.contains(origem)) origem.focus();
}

document.addEventListener('keydown', e => {
  if(!$('#overlayPeca').classList.contains('aberto')) return;
  if(e.key === 'Escape'){ e.stopPropagation(); fecharPeca(); return; }
  if(e.key === 'Enter' && pecaEstado?.modo === 'vendas' && e.target.closest('#pecaCaixa input')){
    e.preventDefault(); $('#pecaAdicionar')?.click(); return;
  }
  if(e.key === 'Tab'){                         // o foco não escapa do popup
    const foco = [...$('#pecaCaixa').querySelectorAll('button,input,textarea')].filter(x => !x.disabled && x.offsetParent);
    if(!foco.length) return;
    const primeiro = foco[0], ultimo = foco[foco.length - 1];
    if(e.shiftKey && document.activeElement === primeiro){ e.preventDefault(); ultimo.focus(); }
    else if(!e.shiftKey && document.activeElement === ultimo){ e.preventDefault(); primeiro.focus(); }
  }
}, true);

/* O botão de fechar usa data-fechar, que não sabe devolver o foco: este
   ouvinte roda antes e cuida disso. */
document.addEventListener('click', e => {
  const fechar = e.target.closest('[data-fechar="overlayPeca"]');
  if(fechar){ e.stopPropagation(); fecharPeca(); }
  else if(e.target.id === 'overlayPeca'){ e.stopPropagation(); fecharPeca(); }
}, true);

$('#pecaCaixa').addEventListener('input', e => {
  if(e.target.id === 'pecaQtd' || e.target.id === 'pecaDesc') pecaRecalcular(true);
});

$('#pecaCaixa').addEventListener('click', async e => {
  if(!pecaEstado || !pecaEstado.item) return;
  const it = pecaEstado.item;

  const passo = e.target.closest('.peca-passo [data-d]');
  if(passo){
    const campo = $('#pecaQtd'), minimo = pecaEstado.modo === 'vendas' ? 1 : 0;
    campo.value = Math.max(minimo, (parseInt(campo.value, 10) || 0) + +passo.dataset.d);
    pecaRecalcular(true);
    return;
  }

  const atalho = e.target.closest('[data-pct]');
  if(atalho){
    const campo = $('#pecaDesc');
    campo.value = (aNumero(campo.value) === +atalho.dataset.pct) ? '' : atalho.dataset.pct;
    pecaRecalcular(true);
    return;
  }

  if(e.target.closest('#pecaAdicionar')){
    const qtd = Math.max(1, parseInt($('#pecaQtd').value, 10) || 1);
    const desc = limitar(aNumero($('#pecaDesc').value), 0, 100);
    const jaTinha = !!vendaItens.find(x => x.id === it.id);
    const r = vendaColocar({id: it.id, codigo: it.codigo, nome: it.nome, preco: it.preco,
                            quantidade: it.quantidade, minimo: it.minimo, foto: it.foto}, qtd, desc, true);
    if(!r.ok) return;
    fecharPeca();
    if(!r.cortou) toast(jaTinha ? 'Venda atualizada.' : 'Adicionado à venda.', 'ok');
    return;
  }

  if(e.target.closest('#pecaTirar')){
    const i = vendaItens.findIndex(x => x.id === it.id);
    if(i >= 0) vendaItens.splice(i, 1);
    vendaPintar();
    fecharPeca();
    toast('Tirado da venda.');
    return;
  }

  if(e.target.closest('#pecaTextoEditar')){ pecaEstado.editando = true; pecaPintar(); $('#pecaDescEdit').focus(); return; }
  if(e.target.closest('#pecaTextoCancelar')){ pecaEstado.editando = false; pecaPintar(); return; }

  if(e.target.closest('#pecaTextoSalvar')){
    const r = await api('peca_textos_salvar', it.id, $('#pecaDescEdit').value, $('#pecaFichaEdit').value);
    if(!r.ok) return toast(r.erro, 'erro');
    it.descricao = $('#pecaDescEdit').value.trim();
    it.ficha = $('#pecaFichaEdit').value.trim();
    pecaEstado.editando = false;
    pecaPintar();
    toast('Textos salvos.', 'ok');
    return;
  }

  if(e.target.closest('#pecaFotoBtn')){
    const escolha = await api('escolher_imagem');
    if(!escolha.ok) return toast(escolha.erro, 'erro');
    if(escolha.cancelado) return;
    toast('Enviando a foto…');
    const up = await api('foto_enviar', it.id, escolha.arquivo);
    if(!up.ok) return toast(up.erro, 'erro');
    it.foto = up.foto;
    pecaPintar();
    toast('Foto salva. As três máquinas passam a ver.', 'ok');
    pecaEstado.aoMudar?.();
    return;
  }

  if(e.target.closest('#pecaSalvar')){
    const qtd = $('#pecaQtd').value.trim();
    if(!/^\d+$/.test(qtd)) return toast('A quantidade precisa ser um número inteiro, de 0 para cima.', 'erro');
    const botao = $('#pecaSalvar'); botao.disabled = true;
    /* 'ajuste': baixar a quantidade aqui corrige a contagem, não é venda. Venda
       tem a tela dela. */
    const r = await api('item_atualizar', it.id, it.nome, $('#pecaCusto').value, qtd, it.minimo, 'manter', 'ajuste');
    botao.disabled = false;
    if(!r.ok) return toast(r.erro, 'erro');
    const nova = await api('peca_ficha', it.id, 'adm');
    if(nova.ok){ pecaEstado.item = nova.item; pecaPintar(); }
    toast('Salvo.', 'ok');
    pecaEstado.aoMudar?.();
  }
});

/* ------------------------------------------------- no balcão e no admin */
let vendaBusca = null, adminBusca = null;

function abrirBuscaVenda(){
  $('#vendaBuscaPainel').hidden = false;
  if(!vendaBusca) vendaBusca = montarBuscaVeiculo($('#vendaBuscaRaiz'), 'vendas');
  vendaBusca.focar();
  vendaPintar();
}

function fecharBuscaVenda(){
  if($('#overlayPeca').classList.contains('aberto')) fecharPeca();
  $('#vendaBuscaPainel').hidden = true;
}

$('#vendaBuscar')?.addEventListener('click', abrirBuscaVenda);
$('#vendaBuscaVoltar')?.addEventListener('click', fecharBuscaVenda);
document.addEventListener('keydown', e => {
  if(e.key === 'Escape' && !$('#vendaBuscaPainel').hidden
     && !$('#overlayPeca').classList.contains('aberto')) fecharBuscaVenda();
});

function abrirBuscaAdmin(){
  if(!adminBusca) adminBusca = montarBuscaVeiculo($('#adminBuscaRaiz'), 'adm');
  adminBusca.focar();
}

/* ==========================================================================
   INICIALIZAÇÃO
   ========================================================================== */
let iniciado = false, iniciadoAdmin = false;

async function iniciarAdmin(){
  iniciadoAdmin = true;
  irPara('estoque');
  carregarSync();
  setInterval(carregarSync, 10000);   // o placar se atualiza sozinho
  carregarVersao(true);               // silencioso: só marca a pílula
}

async function iniciar(){
  if(iniciado) return;
  iniciado = true;
  const r = await api('config_ler');
  if(r.ok){ cfg.minimo = r.estoque_minimo; cfg.som = !!r.som_bip; }
  /* Os parâmetros de preço vêm do Python; sem isto a tela calcularia com o
     padrão do arquivo, que pode não ser o que a loja configurou. */
  const rp = await api('precificacao_ler');
  if(rp && rp.ok) PRECOS = rp.parametros;
  /* Não abre nenhum modo: quem decide é a porta de entrada. */
}
if(window.pywebview) iniciar();
else window.addEventListener('pywebviewready', iniciar);
setTimeout(iniciar, 500);

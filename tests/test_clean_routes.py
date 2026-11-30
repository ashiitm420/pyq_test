def test_clean_routes_reload_and_unknown_paths(client):
    for path in ('/','/about','/bookmarks','/progress','/admin','/admin/login','/course/1','/attempt/7','/result/7','/exam/Quiz%201'):
        response=client.get(path)
        assert response.status_code==200,path
        assert '<div id="app">' in response.text
    assert client.get('/paper/42').status_code==404
    assert client.get('/unknown-page').status_code==404
    assert client.get('/assets/missing.js').status_code==404
    assert client.get('/api/not-a-real-endpoint').status_code==404
